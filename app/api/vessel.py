from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access import get_visible_vessel, visible_vessels
from app.core.auth import get_current_user, required_roles
from app.core.roles import RoleName
from app.db.dependency import get_db
from app.models.vessel import Vessel
from app.schemas.vessel import VesselCreate, VesselResponse

router = APIRouter(prefix="/vessels", tags=["Vessels"])


@router.post("/", response_model=VesselResponse, status_code=status.HTTP_201_CREATED)
def create_vessel(
    vessel_data: VesselCreate,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE])),
):
    new_vessel = Vessel(**vessel_data.model_dump())
    db.add(new_vessel)
    db.commit()
    db.refresh(new_vessel)
    return new_vessel


@router.get("/", response_model=list[VesselResponse])
def get_vessels(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return visible_vessels(db, user).order_by(Vessel.vessel_id).all()


@router.get("/{vessel_id}", response_model=VesselResponse)
def get_vessel(vessel_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    # Previously compared against "Overseeing Team" (typo), so overseeing users were always denied.
    return get_visible_vessel(db, user, vessel_id)
