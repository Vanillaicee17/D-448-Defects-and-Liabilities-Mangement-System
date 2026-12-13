from enum import Enum


class RoleName(str, Enum):
    ADMIN = "Admin"
    GUARANTEE = "GuaranteeDept"
    OVERSEEING = "OverseeingTeam"
    VENDOR = "Vendor"


def role_of(user) -> str | None:
    """Return the user's role name, or None if the user has no (valid) role."""
    return user.role.role_name if user is not None and user.role is not None else None
