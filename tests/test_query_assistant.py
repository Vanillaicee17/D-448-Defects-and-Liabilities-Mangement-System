"""NL -> tool-call assistant and MCP tools: allow-listing, validation and RBAC scoping."""
import pytest

from app.api.assistant import get_assistant
from app.core.auth import create_access_token
from app.main import app
from app.services.query_assistant import QueryAssistant
from mcp.server.mcpserver.exceptions import ToolError as MCPToolError

from app.services.query_tools import ToolError, run_tool
from tests.fakes import FakeLLM


def tool_call(name, args):
    return [{"function": {"name": name, "arguments": args}}]


@pytest.fixture()
def use_llm():
    def _set(fake):
        app.dependency_overrides[get_assistant] = lambda: QueryAssistant(client=fake)
        return fake
    yield _set
    app.dependency_overrides.pop(get_assistant, None)


def ask(client, headers, q="How many defects are open?"):
    return client.post("/assistant/query", headers=headers, json={"question": q})


def test_question_mapped_to_tool_call(client, auth, use_llm, world):
    fake = use_llm(FakeLLM(tool_calls=tool_call("list_defects", {"status": "ASSIGNED"})))
    r = ask(client, auth("guarantee"))
    assert r.status_code == 200
    body = r.json()
    assert body["tool"] == "list_defects" and body["arguments"]["status"] == "ASSIGNED"
    assert [d["defect_id"] for d in body["result"]["defects"]] == [world["defect_a"].defect_id]
    # The model is offered only the allow-listed tools.
    assert {t["function"]["name"] for t in fake.calls[0]["tools"]} == {
        "list_defects", "get_defect", "defect_stats", "list_vessels", "expiring_guarantees"}


def test_results_scoped_to_caller(client, auth, use_llm, world):
    use_llm(FakeLLM(tool_calls=tool_call("list_defects", {})))
    body = ask(client, auth("overseer_b")).json()
    assert [d["defect_id"] for d in body["result"]["defects"]] == [world["defect_b"].defect_id]


def test_cannot_fetch_other_org_defect_via_llm(client, auth, use_llm, world):
    use_llm(FakeLLM(tool_calls=tool_call("get_defect", {"defect_id": world["defect_b"].defect_id})))
    assert ask(client, auth("overseer_a")).status_code == 404


def test_unknown_tool_rejected(client, auth, use_llm, world):
    use_llm(FakeLLM(tool_calls=tool_call("drop_table", {"name": "users"})))
    r = ask(client, auth("guarantee"))
    assert r.status_code == 422 and "Unknown tool" in r.json()["detail"]


def test_extra_or_invalid_args_rejected(client, auth, use_llm, world):
    use_llm(FakeLLM(tool_calls=tool_call("list_defects", {"sql": "1=1; DROP TABLE users"})))
    assert ask(client, auth("guarantee")).status_code == 422
    use_llm(FakeLLM(tool_calls=tool_call("list_defects", {"limit": 100000})))
    assert ask(client, auth("guarantee")).status_code == 422


def test_string_arguments_are_parsed(client, auth, use_llm, world):
    use_llm(FakeLLM(tool_calls=tool_call("defect_stats", '{"group_by": "status"}')))
    body = ask(client, auth("guarantee")).json()
    assert body["result"]["total"] == 2


def test_no_tool_call_returns_no_free_text_answer(client, auth, use_llm, world):
    use_llm(FakeLLM(content="There are 42 open defects.", tool_calls=None))
    body = ask(client, auth("guarantee")).json()
    assert body["answered"] is False and "42" not in str(body)


def test_llm_unavailable_returns_503(client, auth, use_llm, world):
    use_llm(FakeLLM(exc=ConnectionError("down")))
    assert ask(client, auth("guarantee")).status_code == 503


def test_question_length_limited(client, auth, use_llm, world):
    use_llm(FakeLLM())
    assert ask(client, auth("guarantee"), "x" * 501).status_code == 422


# ------------------------------------------------------------ tools direct

def test_text_search_escapes_like_wildcards(db, world):
    _, res = run_tool(db, world["users"]["guarantee"], "list_defects", {"text": "%"})
    assert res["count"] == 0
    _, res = run_tool(db, world["users"]["guarantee"], "list_defects", {"text": "PUMP"})
    assert res["count"] == 1


def test_stats_grouped_and_scoped(db, world):
    _, res = run_tool(db, world["users"]["overseer_a"], "defect_stats", {"group_by": "vessel"})
    assert res["groups"] == [{"vessel_id": world["vessel_a"].vessel_id, "vessel": "Alpha", "count": 1}]
    _, res = run_tool(db, world["users"]["guarantee"], "defect_stats", {"group_by": "equipment_type"})
    assert res["groups"] == [{"equipment_type": "Main Engine", "count": 2}]


def test_expiring_guarantees(db, world):
    _, res = run_tool(db, world["users"]["guarantee"], "expiring_guarantees", {"within_days": 60})
    assert [v["series_name"] for v in res["vessels"]] == ["Alpha"]
    _, res = run_tool(db, world["users"]["guarantee"], "list_vessels", {"guarantee": "expired"})
    assert [v["series_name"] for v in res["vessels"]] == ["Bravo"]


def test_tool_args_reject_non_object(db, world):
    with pytest.raises(ToolError):
        run_tool(db, world["users"]["guarantee"], "list_defects", ["status", "OPEN"])


# --------------------------------------------------------------------- MCP

def test_mcp_tools_use_caller_identity(db, world, monkeypatch):
    from app import mcp_server

    monkeypatch.setenv("D448_API_TOKEN", create_access_token(world["users"]["overseer_a"].user_id))
    res = mcp_server.list_defects()
    assert [d["defect_id"] for d in res["defects"]] == [world["defect_a"].defect_id]
    with pytest.raises(MCPToolError, match="Defect not found"):
        mcp_server.get_defect(world["defect_b"].defect_id)


def test_mcp_requires_valid_token(db, world, monkeypatch):
    from app import mcp_server

    monkeypatch.delenv("D448_API_TOKEN", raising=False)
    with pytest.raises(MCPToolError, match="D448_API_TOKEN"):
        mcp_server.list_vessels()
    monkeypatch.setenv("D448_API_TOKEN", "not-a-jwt")
    with pytest.raises(MCPToolError, match="Invalid or expired token"):
        mcp_server.list_vessels()


def test_mcp_vendor_cannot_list_vessels(db, world, monkeypatch):
    from app import mcp_server

    monkeypatch.setenv("D448_API_TOKEN", create_access_token(world["users"]["vendor_x"].user_id))
    with pytest.raises(MCPToolError, match="Forbidden"):
        mcp_server.list_vessels()
