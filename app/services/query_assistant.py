"""Natural-language query assistant: maps a user's question to ONE allow-listed tool call.

The LLM only chooses a tool and its arguments; it never writes SQL and never sees
data it wasn't asked to fetch. Arguments are validated, the tool runs with the
caller's own permissions, and the structured result is returned as-is (the model
doesn't paraphrase numbers, so it can't hallucinate them).
"""
import json
import logging
from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.query_tools import TOOLS, run_tool

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You translate questions about a vessel guarantee-defect database into exactly one tool call.
- Always answer by calling exactly one of the provided tools. Never answer from your own knowledge.
- Use only argument values that are stated or clearly implied by the question.
- Today's date is {today}. Resolve relative dates (e.g. "last month") to YYYY-MM-DD.
- If the question cannot be answered with the tools, do not call any tool."""


class AssistantUnavailable(RuntimeError):
    pass


class QueryAssistant:
    def __init__(self, client: Any = None, model: Optional[str] = None):
        self._client = client
        self.model = model or settings.ollama_model

    @property
    def client(self):
        if self._client is None:
            import ollama

            self._client = ollama.Client(host=settings.ollama_host, timeout=settings.llm_timeout_s)
        return self._client

    def answer(self, db: Session, user, question: str) -> dict:
        try:
            response = self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT.format(today=date.today().isoformat())},
                    {"role": "user", "content": question},
                ],
                tools=[t.ollama_schema() for t in TOOLS.values()],
                options={"temperature": 0},
            )
        except Exception as exc:
            logger.error("Assistant LLM call failed: %s", type(exc).__name__)
            raise AssistantUnavailable() from exc

        calls = response["message"].get("tool_calls") if hasattr(response["message"], "get") else None
        if calls is None:
            calls = getattr(response["message"], "tool_calls", None)
        if not calls:
            return {
                "answered": False,
                "message": "That question can't be answered with the available queries.",
                "supported_queries": {name: t.description for name, t in TOOLS.items()},
            }

        fn = calls[0]["function"]
        name = fn["name"]
        raw_args = fn.get("arguments") if hasattr(fn, "get") else getattr(fn, "arguments", None)
        if isinstance(raw_args, str):
            try:
                raw_args = json.loads(raw_args)
            except json.JSONDecodeError:
                raw_args = None

        args, result = run_tool(db, user, name, raw_args)
        return {"answered": True, "tool": name, "arguments": args, "result": result}
