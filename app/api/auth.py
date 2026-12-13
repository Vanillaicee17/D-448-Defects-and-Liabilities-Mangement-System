from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import REFRESH, create_access_token, create_refresh_token, get_current_user, user_from_token
from app.core.roles import role_of
from app.core.config import settings
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import DUMMY_PASSWORD_HASH, verify_password
from app.db.dependency import get_db
from app.models.user import User
from app.schemas.user import RefreshRequest, UserLogin

router = APIRouter(prefix="/auth", tags=["Auth"])

login_limiter = SlidingWindowLimiter(settings.login_max_attempts, settings.login_window_s)
# Looser per-IP limit catches password spraying across many emails.
ip_limiter = SlidingWindowLimiter(settings.login_max_attempts * 4, settings.login_window_s)


@router.post("/login")
def login(credentials: UserLogin, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    email = credentials.email.lower()
    account_key = f"{ip}|{email}"

    login_limiter.check(account_key)
    ip_limiter.check(ip)

    db_user = db.query(User).filter(User.email == credentials.email).first()
    # Always run bcrypt so response time doesn't reveal whether the email exists.
    password_ok = verify_password(credentials.password, db_user.password_hash if db_user else DUMMY_PASSWORD_HASH)

    if not db_user or not password_ok:
        login_limiter.hit(account_key)
        ip_limiter.hit(ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    login_limiter.reset(account_key)
    return {
        "access_token": create_access_token(db_user.user_id),
        "refresh_token": create_refresh_token(db_user.user_id),
        "token_type": "bearer",
    }


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    # Token comes in the JSON body (not the query string, where it would end up in logs).
    user = user_from_token(db, body.refresh_token, REFRESH)
    return {"access_token": create_access_token(user.user_id), "token_type": "bearer"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    """Who am I: used by the UI to tailor navigation and actions to the caller's role."""
    return {
        "user_id": user.user_id,
        "name": user.name,
        "email": user.email,
        "role": role_of(user),
        "organisation": user.organisation,
        "vendor_id": user.vendor_id,
        "vendor_name": user.vendor.name if user.vendor else None,
    }
