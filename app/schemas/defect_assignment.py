from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class AssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    defect_id: int = Field(gt=0)
    vendor_id: int = Field(gt=0, description="Vendor company id")


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    assignment_id: int
    defect_id: int
    vendor_id: int
    assigned_by: Optional[int] = None
    assignment_date: Optional[date] = None
