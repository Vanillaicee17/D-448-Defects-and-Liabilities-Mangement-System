from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.services.defect_workflow import DefectStatus


class DefectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vessel_id: int = Field(gt=0)
    equipment_id: int = Field(gt=0)
    description: str = Field(min_length=3, max_length=4000)


class DefectStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DefectStatus


class DefectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    defect_id: int
    vessel_id: int
    equipment_id: int
    description: str
    status: str
    created_at: Optional[date] = None
    cost_to_shipyard: Optional[int] = None
    date_of_liquidation: Optional[date] = None
