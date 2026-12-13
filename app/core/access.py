"""Object-level authorization (BOLA/IDOR protection).

Every read of a defect, vessel or equipment row goes through these scoped queries,
so the REST API, the NL query assistant and the MCP server all enforce the same rules:

* GuaranteeDept  - all records
* OverseeingTeam - records belonging to vessels of their own organisation
* Vendor         - only defects assigned to their vendor company
* anything else  - denied (deny by default)

Single-object lookups return 404 (not 403) for records outside the caller's scope,
so IDs belonging to other organisations cannot be enumerated.
"""
from fastapi import HTTPException, status
from sqlalchemy.orm import Query, Session

from app.core.roles import RoleName, role_of
from app.models.defect import Defect
from app.models.equipment import Equipment
from app.models.vendor_assignment import VendorAssignment
from app.models.vessel import Vessel


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


def visible_defects(db: Session, user) -> Query:
    role = role_of(user)
    query = db.query(Defect)

    if role == RoleName.GUARANTEE:
        return query
    if role == RoleName.OVERSEEING and user.organisation:
        return query.join(Vessel, Defect.vessel_id == Vessel.vessel_id).filter(
            Vessel.organisation == user.organisation
        )
    if role == RoleName.VENDOR and user.vendor_id:
        return query.join(VendorAssignment, VendorAssignment.defect_id == Defect.defect_id).filter(
            VendorAssignment.vendor_id == user.vendor_id
        )
    raise _forbidden()


def get_visible_defect(db: Session, user, defect_id: int) -> Defect:
    defect = visible_defects(db, user).filter(Defect.defect_id == defect_id).first()
    if defect is None:
        raise HTTPException(status_code=404, detail="Defect not found")
    return defect


def visible_vessels(db: Session, user) -> Query:
    role = role_of(user)
    query = db.query(Vessel)

    if role == RoleName.GUARANTEE:
        return query
    if role == RoleName.OVERSEEING and user.organisation:
        return query.filter(Vessel.organisation == user.organisation)
    raise _forbidden()


def get_visible_vessel(db: Session, user, vessel_id: int) -> Vessel:
    vessel = visible_vessels(db, user).filter(Vessel.vessel_id == vessel_id).first()
    if vessel is None:
        raise HTTPException(status_code=404, detail="Vessel not found")
    return vessel


def visible_equipment(db: Session, user) -> Query:
    role = role_of(user)
    query = db.query(Equipment)

    if role == RoleName.GUARANTEE:
        return query
    if role == RoleName.OVERSEEING and user.organisation:
        return query.join(Vessel, Equipment.vessel_id == Vessel.vessel_id).filter(
            Vessel.organisation == user.organisation
        )
    raise _forbidden()
