from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.access import get_visible_defect, visible_defects
from app.core.auth import get_current_user, required_roles
from app.core.roles import RoleName, role_of
from app.db.dependency import get_db
from app.models.defect import Defect
from app.models.defect_history import DefectHistory
from app.models.equipment import Equipment
from app.models.vessel import Vessel
from app.schemas.defect import DefectCreate, DefectResponse, DefectStatusUpdate
from app.schemas.defect_history import DefectHistoryResponse
from app.services.defect_workflow import DefectStatus, allowed_roles
from app.services.history_logger import log_history

router = APIRouter(prefix="/defects", tags=["Defects"])


@router.post("/", response_model=DefectResponse, status_code=status.HTTP_201_CREATED)
def create_defect(
    defect_data: DefectCreate,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.OVERSEEING])),
):
    # Check vessel ownership first, so other organisations' equipment ids can't be probed.
    vessel = db.query(Vessel).filter(Vessel.vessel_id == defect_data.vessel_id).first()
    if not vessel or vessel.organisation != user.organisation:
        raise HTTPException(status_code=404, detail="Vessel not found")

    equipment = db.query(Equipment).filter(Equipment.equipment_id == defect_data.equipment_id).first()
    if not equipment:
        raise HTTPException(status_code=404, detail="Equipment not found")
    if equipment.vessel_id != vessel.vessel_id:
        raise HTTPException(status_code=400, detail="Equipment does not belong to vessel")

    new_defect = Defect(
        vessel_id=vessel.vessel_id,
        equipment_id=equipment.equipment_id,
        description=defect_data.description,
        status=DefectStatus.OPEN.value,
    )
    db.add(new_defect)
    db.flush()

    log_history(db=db, defect_id=new_defect.defect_id, user_id=user.user_id, action="CREATED")
    db.commit()
    db.refresh(new_defect)
    return new_defect


@router.get("/", response_model=list[DefectResponse])
def get_defects(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    return visible_defects(db, user).order_by(Defect.defect_id).offset(skip).limit(limit).all()


@router.get("/{defect_id}", response_model=DefectResponse)
def get_defect(defect_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return get_visible_defect(db, user, defect_id)


@router.patch("/{defect_id}/status", response_model=DefectResponse)
def update_status(
    defect_id: int,
    data: DefectStatusUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # Object-level check: vendors can only touch defects assigned to their company,
    # overseeing teams only their organisation's (previously any vendor could update any defect).
    defect = get_visible_defect(db, user, defect_id)

    roles = allowed_roles(defect.status, data.status)
    if roles is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change status from {defect.status} to {data.status.value}",
        )
    if role_of(user) not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    old_status = defect.status
    defect.status = data.status.value
    log_history(
        db=db,
        defect_id=defect.defect_id,
        user_id=user.user_id,
        action="STATUS_UPDATE",
        old_value=old_status,
        new_value=data.status.value,
    )
    db.commit()
    db.refresh(defect)
    return defect


@router.get("/{defect_id}/history", response_model=list[DefectHistoryResponse])
def get_history(defect_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    defect = get_visible_defect(db, user, defect_id)
    return (
        db.query(DefectHistory)
        .filter(DefectHistory.defect_id == defect.defect_id)
        .order_by(DefectHistory.timestamp.desc())
        .all()
    )
