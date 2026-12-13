"""Model Context Protocol (MCP) server for natural-language querying of defect data.

Lets an MCP client (Claude Desktop, Claude Code, ...) answer questions such as
"which defects on vessel 3 are still open?" without anyone writing SQL.

Security model:
* Tools are read-only and come from the same allow-listed, schema-validated tool
  set as the REST query assistant (`app.services.query_tools`). No raw SQL.
* The server acts as a specific application user, identified by an access token
  (D448_API_TOKEN, obtained from POST /auth/login). The token is verified on every
  call (signature, expiry, user still exists), and all results are scoped by that
  user's role and organisation, exactly as in the REST API.
* stdio transport only: nothing listens on the network. Logs go to stderr.

Run:  D448_API_TOKEN=<access token> python -m app.mcp_server
"""
import logging
import os
import sys
from typing import Literal, Optional

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as MCPToolError
from mcp.types import ToolAnnotations

from app.core.auth import ACCESS, user_from_token
from app.db.session import SessionLocal
from app.services.query_tools import StatusLiteral, ToolError, run_tool

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
logger = logging.getLogger("d448.mcp")

mcp = MCPServer("d448-defects", instructions="Read-only access to vessel guarantee defects, scoped to your user.")

# Every tool is read-only and has no side effects outside the database it reads.
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def _call(tool: str, **kwargs) -> dict:
    token = os.getenv("D448_API_TOKEN")
    if not token:
        raise MCPToolError("D448_API_TOKEN is not set; obtain an access token via POST /auth/login")

    db = SessionLocal()
    try:
        user = user_from_token(db, token, ACCESS)
        _, result = run_tool(db, user, tool, kwargs)
        return result
    except HTTPException as exc:
        # Anticipated failures: return only the safe, user-facing message
        # (e.g. "Forbidden", "Defect not found"). Any other exception is reported
        # to the client as a generic error, with details kept in the server log.
        raise MCPToolError(str(exc.detail)) from None
    except ToolError as exc:
        raise MCPToolError(str(exc)) from None
    finally:
        db.close()


@mcp.tool(annotations=READ_ONLY)
def list_defects(
    status: Optional[StatusLiteral] = None,
    vessel_id: Optional[int] = None,
    equipment_id: Optional[int] = None,
    created_after: Optional[str] = None,
    created_before: Optional[str] = None,
    text: Optional[str] = None,
    limit: int = 25,
) -> dict:
    """List defects visible to you, with optional filters. Dates are YYYY-MM-DD."""
    return _call(
        "list_defects",
        status=status,
        vessel_id=vessel_id,
        equipment_id=equipment_id,
        created_after=created_after,
        created_before=created_before,
        text=text,
        limit=limit,
    )


@mcp.tool(annotations=READ_ONLY)
def get_defect(defect_id: int) -> dict:
    """Get a single defect, including its full change history."""
    return _call("get_defect", defect_id=defect_id)


@mcp.tool(annotations=READ_ONLY)
def defect_stats(group_by: Literal["status", "vessel", "equipment_type"] = "status") -> dict:
    """Count defects grouped by status, vessel or equipment type."""
    return _call("defect_stats", group_by=group_by)


@mcp.tool(annotations=READ_ONLY)
def list_vessels(guarantee: Literal["active", "expired", "any"] = "any", limit: int = 50) -> dict:
    """List vessels, optionally filtered by whether their guarantee period is active or expired."""
    return _call("list_vessels", guarantee=guarantee, limit=limit)


@mcp.tool(annotations=READ_ONLY)
def expiring_guarantees(within_days: int = 90) -> dict:
    """List vessels whose guarantee period ends within the given number of days."""
    return _call("expiring_guarantees", within_days=within_days)


if __name__ == "__main__":
    mcp.run(transport="stdio")
