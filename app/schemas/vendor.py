from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

_PHONE = r"^\+?[0-9 ()\-]{6,20}$"


class VendorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str = Field(pattern=_PHONE)
    address: str = Field(min_length=1, max_length=255)


class VendorUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, pattern=_PHONE)
    address: Optional[str] = Field(default=None, min_length=1, max_length=255)


class VendorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vendor_id: int
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
