from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import get_visible_vessel, visible_equipment
from app.core.auth import required_roles
from app.core.roles import RoleName
from app.db.dependency import get_db
from app.models.equipment import Equipment
from app.models.equipment_master import EquipmentMaster
from app.models.vendor import Vendor
from app.models.vessel import Vessel
from app.schemas.equipment import EquipmentCreate, EquipmentResponse, EquipmentTypeCreate, EquipmentTypeResponse

router = APIRouter(prefix="/equipment", tags=["Equipment"])


@router.post("/types", response_model=EquipmentTypeResponse, status_code=status.HTTP_201_CREATED)
def create_equipment_type(
    data: EquipmentTypeCreate,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.ADMIN, RoleName.GUARANTEE])),
):
    new_type = EquipmentMaster(name=data.name, manufacturer=data.manufacturer, model_no=data.model_no)
    db.add(new_type)
    db.commit()
    db.refresh(new_type)
    return new_type


@router.get("/types", response_model=list[EquipmentTypeResponse])
def get_equipment_types(
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.ADMIN, RoleName.GUARANTEE, RoleName.OVERSEEING])),
):
    return db.query(EquipmentMaster).all()


@router.post("/", response_model=EquipmentResponse, status_code=status.HTTP_201_CREATED)
def create_equipment(
    data: EquipmentCreate,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE])),
):
    if not db.query(Vessel).filter(Vessel.vessel_id == data.vessel_id).first():
        raise HTTPException(404, "Vessel not found")
    if not db.query(Vendor).filter(Vendor.vendor_id == data.vendor_id).first():
        raise HTTPException(404, "Vendor not found")
    if not db.query(EquipmentMaster).filter(EquipmentMaster.equipment_type_id == data.equipment_type_id).first():
        raise HTTPException(404, "Equipment type not found")

    new_equipment = Equipment(
        vessel_id=data.vessel_id,
        vendor_id=data.vendor_id,
        equipment_type_id=data.equipment_type_id,
        serial_no=data.serial_no,
    )
    db.add(new_equipment)
    db.commit()
    db.refresh(new_equipment)
    return new_equipment


@router.get("/", response_model=list[EquipmentResponse])
def get_equipment(
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE, RoleName.OVERSEEING])),
):
    # Scoped: OverseeingTeam previously received every organisation's equipment.
    return visible_equipment(db, user).all()


@router.get("/vessel/{vessel_id}", response_model=list[EquipmentResponse])
def get_equipment_by_vessel(
    vessel_id: int,
    db: Session = Depends(get_db),
    user=Depends(required_roles([RoleName.GUARANTEE, RoleName.OVERSEEING])),
):
    vessel = get_visible_vessel(db, user, vessel_id)
    return db.query(Equipment).filter(Equipment.vessel_id == vessel.vessel_id).all()
