"""Read-only, RBAC-scoped query tools for natural-language access to defect data.

Shared by the LLM query assistant (POST /assistant/query) and the MCP server.
Design constraints:
* No raw SQL is ever built from model or user input: each tool is a fixed ORM query
  whose arguments are validated by a strict Pydantic model (`extra="forbid"`).
* Every query starts from the caller's scoped query in `app.core.access`, so an
  LLM (or MCP client) can only ever see what the authenticated user could see via REST.
* Result sizes are capped.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import get_visible_defect, visible_defects, visible_vessels
from app.models.defect import Defect
from app.models.defect_history import DefectHistory
from app.models.equipment import Equipment
from app.models.equipment_master import EquipmentMaster
from app.models.vessel import Vessel

StatusLiteral = Literal["OPEN", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "ACCEPTED", "REJECTED", "CLOSED"]


class ToolError(ValueError):
    """Client-safe tool error."""


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListDefectsArgs(_Args):
    status: Optional[StatusLiteral] = Field(None, description="Filter by defect status")
    vessel_id: Optional[int] = Field(None, gt=0, description="Filter by vessel id")
    equipment_id: Optional[int] = Field(None, gt=0, description="Filter by equipment id")
    created_after: Optional[date] = Field(None, description="Only defects created on/after this date (YYYY-MM-DD)")
    created_before: Optional[date] = Field(None, description="Only defects created on/before this date (YYYY-MM-DD)")
    text: Optional[str] = Field(None, max_length=100, description="Case-insensitive text to search in descriptions")
    limit: int = Field(25, ge=1, le=100, description="Maximum number of results")


class GetDefectArgs(_Args):
    defect_id: int = Field(gt=0, description="Defect id")


class DefectStatsArgs(_Args):
    group_by: Literal["status", "vessel", "equipment_type"] = Field(
        "status", description="Dimension to count defects by"
    )


class ListVesselsArgs(_Args):
    guarantee: Literal["active", "expired", "any"] = Field(
        "any", description="Filter by whether the guarantee period is still running"
    )
    limit: int = Field(50, ge=1, le=100)


class ExpiringGuaranteesArgs(_Args):
    within_days: int = Field(90, ge=1, le=730, description="Guarantee periods ending within this many days")


# --------------------------------------------------------------------- tools


def _defect_dict(d: Defect) -> dict:
    return {
        "defect_id": d.defect_id,
        "vessel_id": d.vessel_id,
        "equipment_id": d.equipment_id,
        "description": d.description,
        "status": d.status,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def _vessel_dict(v: Vessel) -> dict:
    return {
        "vessel_id": v.vessel_id,
        "series_name": v.series_name,
        "shipyard_yard_number": v.shipyard_yard_number,
        "organisation": v.organisation,
        "delivery_date": v.delivery_date.isoformat() if v.delivery_date else None,
        "guarantee_end": v.date_till_guarantee_period.isoformat() if v.date_till_guarantee_period else None,
    }


def list_defects(db: Session, user, a: ListDefectsArgs) -> dict:
    q = visible_defects(db, user)
    if a.status:
        q = q.filter(Defect.status == a.status)
    if a.vessel_id:
        q = q.filter(Defect.vessel_id == a.vessel_id)
    if a.equipment_id:
        q = q.filter(Defect.equipment_id == a.equipment_id)
    if a.created_after:
        q = q.filter(Defect.created_at >= a.created_after)
    if a.created_before:
        q = q.filter(Defect.created_at <= a.created_before)
    if a.text:
        # Bound parameter + escaped LIKE wildcards: no SQL or wildcard injection.
        q = q.filter(func.lower(Defect.description).contains(a.text.lower(), autoescape=True))
    rows = q.order_by(Defect.defect_id.desc()).limit(a.limit).all()
    return {"count": len(rows), "defects": [_defect_dict(d) for d in rows]}


def get_defect(db: Session, user, a: GetDefectArgs) -> dict:
    d = get_visible_defect(db, user, a.defect_id)
    history = (
        db.query(DefectHistory)
        .filter(DefectHistory.defect_id == d.defect_id)
        .order_by(DefectHistory.timestamp.asc())
        .limit(100)
        .all()
    )
    return {
        **_defect_dict(d),
        "history": [
            {
                "action": h.action,
                "old_value": h.old_value,
                "new_value": h.new_value,
                "timestamp": h.timestamp.isoformat() if h.timestamp else None,
            }
            for h in history
        ],
    }


def defect_stats(db: Session, user, a: DefectStatsArgs) -> dict:
    # Re-use the caller's scoped query as an id subquery so grouping joins can't widen access.
    scoped_ids = select(visible_defects(db, user).with_entities(Defect.defect_id).subquery().c.defect_id)
    count = func.count(Defect.defect_id)

    if a.group_by == "status":
        keys = (Defect.status,)
        q = db.query(*keys, count).select_from(Defect)
    elif a.group_by == "vessel":
        keys = (Vessel.vessel_id, Vessel.series_name)
        q = db.query(*keys, count).select_from(Defect).join(Vessel, Defect.vessel_id == Vessel.vessel_id)
    else:
        keys = (EquipmentMaster.name,)
        q = (
            db.query(*keys, count)
            .select_from(Defect)
            .join(Equipment, Defect.equipment_id == Equipment.equipment_id)
            .join(EquipmentMaster, Equipment.equipment_type_id == EquipmentMaster.equipment_type_id)
        )
    rows = (
        q.filter(Defect.defect_id.in_(scoped_ids))
        .group_by(*keys)
        .order_by(count.desc())
        .limit(100)
        .all()
    )

    if a.group_by == "vessel":
        groups = [{"vessel_id": r[0], "vessel": r[1], "count": r[2]} for r in rows]
    else:
        groups = [{a.group_by: r[0], "count": r[1]} for r in rows]
    return {"group_by": a.group_by, "total": sum(g["count"] for g in groups), "groups": groups}


def list_vessels(db: Session, user, a: ListVesselsArgs) -> dict:
    q = visible_vessels(db, user)
    today = date.today()
    if a.guarantee == "active":
        q = q.filter(Vessel.date_till_guarantee_period >= today)
    elif a.guarantee == "expired":
        q = q.filter(Vessel.date_till_guarantee_period < today)
    rows = q.order_by(Vessel.vessel_id).limit(a.limit).all()
    return {"count": len(rows), "vessels": [_vessel_dict(v) for v in rows]}


def expiring_guarantees(db: Session, user, a: ExpiringGuaranteesArgs) -> dict:
    today = date.today()
    rows = (
        visible_vessels(db, user)
        .filter(Vessel.date_till_guarantee_period >= today)
        .filter(Vessel.date_till_guarantee_period <= today + timedelta(days=a.within_days))
        .order_by(Vessel.date_till_guarantee_period.asc())
        .limit(100)
        .all()
    )
    return {"within_days": a.within_days, "count": len(rows), "vessels": [_vessel_dict(v) for v in rows]}


# ------------------------------------------------------------------ registry


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[_Args]
    fn: Callable[[Session, Any, Any], dict]

    def ollama_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args_model.model_json_schema(),
            },
        }


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool("list_defects", "List defects with optional filters (status, vessel, equipment, dates, text).",
             ListDefectsArgs, list_defects),
        Tool("get_defect", "Get one defect by id, including its full change history.", GetDefectArgs, get_defect),
        Tool("defect_stats", "Count defects grouped by status, vessel or equipment type.", DefectStatsArgs,
             defect_stats),
        Tool("list_vessels", "List vessels, optionally only those whose guarantee is active or expired.",
             ListVesselsArgs, list_vessels),
        Tool("expiring_guarantees", "List vessels whose guarantee period ends within N days.",
             ExpiringGuaranteesArgs, expiring_guarantees),
    )
}


def run_tool(db: Session, user, name: str, raw_args: Any) -> tuple[dict, dict]:
    """Validate a tool call against the allow-list and its schema, then execute it.

    Returns (validated_args, result). Raises ToolError for unknown tools / bad args;
    HTTPException (403/404) propagates from the access layer.
    """
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(f"Unknown tool '{name}'")
    if raw_args is None:
        raw_args = {}
    if not isinstance(raw_args, dict):
        raise ToolError("Tool arguments must be an object")
    # Drop explicit nulls (models often send them for optional params).
    raw_args = {k: v for k, v in raw_args.items() if v is not None}
    try:
        args = tool.args_model.model_validate(raw_args)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'args'}: {e['msg']}" for e in exc.errors())
        raise ToolError(f"Invalid arguments for '{name}': {problems}")
    return args.model_dump(mode="json", exclude_none=True), tool.fn(db, user, args)
