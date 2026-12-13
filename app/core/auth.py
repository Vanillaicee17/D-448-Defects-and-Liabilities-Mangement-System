"""JWT issuing/verification and role-based dependencies (PyJWT, replaces python-jose)."""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.roles import RoleName, role_of
from app.db.dependency import get_db
from app.models.user import User

ACCESS = "access"
REFRESH = "refresh"

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Invalid or expired token") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _create_token(user_id: int, token_type: str, lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)
    # Only the subject is embedded: role/organisation are always re-read from the
    # database so that role changes and deletions take effect immediately.
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + lifetime,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: int) -> str:
    return _create_token(user_id, ACCESS, timedelta(minutes=settings.access_token_expire_min))


def create_refresh_token(user_id: int) -> str:
    return _create_token(user_id, REFRESH, timedelta(days=settings.refresh_token_expire_days))


def decode_token(token: str, expected_type: str) -> int:
    """Validate signature, expiry, required claims and token type; return the user id."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],  # pinned: blocks alg=none / alg confusion
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.PyJWTError:
        raise _unauthorized()

    if payload.get("type") != expected_type:
        raise _unauthorized("Invalid token type")

    try:
        return int(payload["sub"])
    except (TypeError, ValueError):
        raise _unauthorized()


def user_from_token(db: Session, token: str, expected_type: str = ACCESS) -> User:
    user_id = decode_token(token, expected_type)
    user = db.query(User).filter(User.user_id == user_id).first()
    if user is None or user.role is None:
        raise _unauthorized()
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Not authenticated")
    return user_from_token(db, credentials.credentials, ACCESS)


def required_roles(roles):
    allowed = {r.value if isinstance(r, RoleName) else r for r in roles}
    unknown = allowed - {r.value for r in RoleName}
    if unknown:
        # Fail at import time instead of silently locking everyone out (e.g. "Guarantee Dept").
        raise ValueError(f"Unknown role(s) in required_roles: {sorted(unknown)}")

    def role_checker(user: User = Depends(get_current_user)) -> User:
        if role_of(user) not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return role_checker
