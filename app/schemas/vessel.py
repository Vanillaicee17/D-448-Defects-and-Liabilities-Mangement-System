from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator


class VesselCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_name: str = Field(min_length=1, max_length=100)
    shipyard_yard_number: int = Field(gt=0)
    delivery_date: date
    status: str = Field(min_length=1, max_length=100)
    date_till_guarantee_period: date
    organisation: str = Field(min_length=1, max_length=100)

    @field_validator("date_till_guarantee_period")
    @classmethod
    def validation_dates(cls, v: date, info: ValidationInfo) -> date:
        delivery_date = info.data.get("delivery_date")
        if delivery_date and v < delivery_date:
            raise ValueError("Guarantee period must be after delivery date")
        return v


class VesselResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vessel_id: int
    series_name: str | None = None
    shipyard_yard_number: int | None = None
    delivery_date: date | None = None
    status: str | None = None
    date_till_guarantee_period: date | None = None
    organisation: str
