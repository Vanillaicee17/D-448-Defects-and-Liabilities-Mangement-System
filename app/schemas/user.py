from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import BCRYPT_MAX_BYTES


def _check_password(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    if len(v.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"Password must be at most {BCRYPT_MAX_BYTES} bytes")
    classes = [any(c.islower() for c in v), any(c.isupper() for c in v),
               any(c.isdigit() for c in v), any(not c.isalnum() for c in v)]
    if sum(classes) < 3:
        raise ValueError("Password must contain at least 3 of: lowercase, uppercase, digit, symbol")
    return v


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    role_id: int = Field(gt=0)
    organisation: Optional[str] = Field(default=None, max_length=100)
    vendor_id: Optional[int] = Field(default=None, gt=0)

    _pw = field_validator("password")(_check_password)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=2048)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    name: Optional[str] = None
    email: str
    role_id: int
    organisation: Optional[str] = None
    vendor_id: Optional[int] = None


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(default=None, min_length=12, max_length=128)
    role_id: Optional[int] = Field(default=None, gt=0)
    organisation: Optional[str] = Field(default=None, max_length=100)
    vendor_id: Optional[int] = Field(default=None, gt=0)

    _pw = field_validator("password")(_check_password)
