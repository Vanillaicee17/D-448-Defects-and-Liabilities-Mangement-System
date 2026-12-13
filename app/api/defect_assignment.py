from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import required_roles
from app.core.roles import RoleName
from app.db.dependency import get_db
from app.models.defect import Defect
from app.models.vendor import Vendor
from app.models.vendor_assignment import VendorAssignment
from app.schemas.defect_assignment import AssignmentCreate, AssignmentResponse
from app.services.defect_workflow import DefectStatus
from app.services.history_logger import log_history

router = APIRouter(prefix="/assignments", tags=["Assignments"])


@router.post("/", response_model=AssignmentResponse, status_code=status.HTTP_201_CREATED)
def assign_vendor(
    data: AssignmentCreate,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE])),
):
    # Row lock so two concurrent assignments can't both pass the OPEN check
    # (the unique constraint on defect_id is the final backstop).
    defect = db.query(Defect).filter(Defect.defect_id == data.defect_id).with_for_update().first()
    if not defect:
        raise HTTPException(404, "Defect not found")
    if defect.status != DefectStatus.OPEN.value:
        raise HTTPException(409, "Vendor can only be assigned to OPEN defects")

    vendor = db.query(Vendor).filter(Vendor.vendor_id == data.vendor_id).first()
    if not vendor:
        raise HTTPException(404, "Vendor not found")

    if db.query(VendorAssignment).filter(VendorAssignment.defect_id == defect.defect_id).first():
        raise HTTPException(409, "Vendor already assigned")

    assignment = VendorAssignment(
        defect_id=defect.defect_id,
        vendor_id=vendor.vendor_id,
        vessel_id=defect.vessel_id,
        assigned_by=user.user_id,
    )
    db.add(assignment)

    old_status = defect.status
    defect.status = DefectStatus.ASSIGNED.value
    db.flush()

    log_history(db, defect.defect_id, user.user_id, "VENDOR_ASSIGNED", new_value=f"Vendor {vendor.vendor_id}")
    log_history(db, defect.defect_id, user.user_id, "STATUS_UPDATE", old_status, DefectStatus.ASSIGNED.value)

    db.commit()
    db.refresh(assignment)
    return assignment


@router.get("/", response_model=list[AssignmentResponse])
def get_assignments(
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE])),  # was "Guarantee Dept": locked everyone out
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    return db.query(VendorAssignment).order_by(VendorAssignment.assignment_id).offset(skip).limit(limit).all()


@router.get("/vendor_assignment", response_model=list[AssignmentResponse])
def get_vendor_assignments(
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.VENDOR])),
):
    if not user.vendor_id:
        return []
    return db.query(VendorAssignment).filter(VendorAssignment.vendor_id == user.vendor_id).all()
