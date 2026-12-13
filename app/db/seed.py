import logging

from app.core.config import settings
from app.core.roles import RoleName
from app.core.security import hash_password
from app.models.role import Role
from app.models.user import User

logger = logging.getLogger(__name__)


def init_roles(db):
    for name in RoleName:
        if not db.query(Role).filter(Role.role_name == name.value).first():
            db.add(Role(role_name=name.value))
    db.commit()


def init_admin(db):
    """Create the bootstrap admin from ADMIN_EMAIL / ADMIN_PASSWORD (no hard-coded credentials)."""
    if not settings.admin_email or not settings.admin_password:
        logger.warning("ADMIN_EMAIL/ADMIN_PASSWORD not set; skipping bootstrap admin creation.")
        return
    if len(settings.admin_password) < 12:
        raise RuntimeError("ADMIN_PASSWORD must be at least 12 characters.")

    if db.query(User).filter(User.email == settings.admin_email).first():
        return

    admin_role = db.query(Role).filter(Role.role_name == RoleName.ADMIN.value).first()
    db.add(
        User(
            name="Admin",
            email=settings.admin_email,
            password_hash=hash_password(settings.admin_password),
            role_id=admin_role.role_id,
            organisation="SYSTEM",
        )
    )
    db.commit()
    logger.info("Bootstrap admin user created")
