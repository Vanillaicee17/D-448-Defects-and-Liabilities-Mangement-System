from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class EquipmentTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    manufacturer: str = Field(min_length=1, max_length=100)
    model_no: str = Field(min_length=1, max_length=100)


class EquipmentTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    equipment_type_id: int
    name: str
    manufacturer: Optional[str] = None
    model_no: Optional[str] = None


class EquipmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vessel_id: int = Field(gt=0)
    vendor_id: int = Field(gt=0)
    equipment_type_id: int = Field(gt=0)
    serial_no: str = Field(min_length=1, max_length=100)


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    equipment_id: int
    vessel_id: int
    vendor_id: int
    equipment_type_id: int
    serial_no: Optional[str] = None
