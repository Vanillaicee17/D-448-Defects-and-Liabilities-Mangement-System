"""Defect lifecycle state machine.

Replaces free-form status updates: every change must be a known (from -> to)
transition and the caller's role must be allowed to perform it.
OPEN -> ASSIGNED only happens through the vendor-assignment endpoint.
"""
from enum import Enum

from app.core.roles import RoleName


class DefectStatus(str, Enum):
    OPEN = "OPEN"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


S = DefectStatus

TRANSITIONS: dict[tuple[DefectStatus, DefectStatus], set[RoleName]] = {
    (S.ASSIGNED, S.IN_PROGRESS): {RoleName.VENDOR},
    (S.IN_PROGRESS, S.RESOLVED): {RoleName.VENDOR},
    (S.RESOLVED, S.ACCEPTED): {RoleName.GUARANTEE},
    (S.RESOLVED, S.REJECTED): {RoleName.GUARANTEE},
    (S.REJECTED, S.IN_PROGRESS): {RoleName.VENDOR},
    (S.ACCEPTED, S.CLOSED): {RoleName.GUARANTEE},
}


def allowed_roles(current: str, new: DefectStatus) -> set[RoleName] | None:
    """Return the roles allowed to make this transition, or None if it is not a valid transition."""
    try:
        current_status = DefectStatus(current)
    except ValueError:
        return None
    return TRANSITIONS.get((current_status, new))
