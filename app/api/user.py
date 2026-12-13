from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import required_roles
from app.core.roles import RoleName
from app.core.security import hash_password
from app.db.dependency import get_db
from app.models.role import Role
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])

admin_only = required_roles([RoleName.ADMIN])


def _validate_role_and_vendor(db: Session, role_id: int, vendor_id: int | None) -> None:
    role = db.query(Role).filter(Role.role_id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.role_name == RoleName.VENDOR.value:
        if not vendor_id or not db.query(Vendor).filter(Vendor.vendor_id == vendor_id).first():
            raise HTTPException(status_code=400, detail="Vendor users must be linked to an existing vendor_id")
    elif vendor_id is not None:
        raise HTTPException(status_code=400, detail="Only Vendor users can have a vendor_id")


@router.get("/", response_model=list[UserResponse])
def list_users(
    db: Session = Depends(get_db),
    user=Depends(admin_only),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    return db.query(User).order_by(User.user_id).offset(skip).limit(limit).all()


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), user=Depends(admin_only)):
    # Declared before /{user_id} so "roles" isn't parsed as a user id.
    return [{"role_id": r.role_id, "role_name": r.role_name} for r in db.query(Role).order_by(Role.role_id)]


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: UserCreate, db: Session = Depends(get_db), user=Depends(admin_only)):
    if db.query(User).filter(User.email == user_data.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    _validate_role_and_vendor(db, user_data.role_id, user_data.vendor_id)

    new_user = User(
        name=user_data.name,
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        role_id=user_data.role_id,
        organisation=user_data.organisation,
        vendor_id=user_data.vendor_id,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db), user=Depends(admin_only)):
    user_data = db.query(User).filter(User.user_id == user_id).first()
    if not user_data:
        raise HTTPException(status_code=404, detail="User not found")
    return user_data


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(user_id: int, user_data: UserUpdate, db: Session = Depends(get_db), user=Depends(admin_only)):
    db_user = db.query(User).filter(User.user_id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")

    changes = user_data.model_dump(exclude_unset=True)

    if "email" in changes:
        existing = db.query(User).filter(User.email == changes["email"]).first()
        if existing and existing.user_id != user_id:
            raise HTTPException(status_code=400, detail="Email already exists")

    if db_user.user_id == user.user_id and "role_id" in changes and changes["role_id"] != db_user.role_id:
        raise HTTPException(status_code=400, detail="You cannot change your own role")

    # Validate the resulting role/vendor combination, not just the changed fields.
    _validate_role_and_vendor(
        db, changes.get("role_id", db_user.role_id), changes.get("vendor_id", db_user.vendor_id)
    )

    if "password" in changes:
        db_user.password_hash = hash_password(changes.pop("password"))
    for field, value in changes.items():
        setattr(db_user, field, value)

    db.commit()
    db.refresh(db_user)
    return db_user


@router.delete("/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), user=Depends(admin_only)):
    db_user = db.query(User).filter(User.user_id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.user_id == user.user_id:
        raise HTTPException(400, "Cannot delete yourself")

    db.delete(db_user)
    db.commit()
    return {"message": "User deleted successfully"}
