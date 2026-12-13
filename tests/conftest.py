"""Shared fixtures: in-memory SQLite DB, seeded with two organisations, two vendor
companies and one user per role, so access-control rules can be tested across tenants."""
import os

# Must be set before the app (and its settings) are imported.
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789abcdef"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD", None)

from datetime import date, timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.auth import ip_limiter, login_limiter  # noqa: E402
from app.core.auth import create_access_token  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import init_roles  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.defect import Defect  # noqa: E402
from app.models.equipment import Equipment  # noqa: E402
from app.models.equipment_master import EquipmentMaster  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vendor import Vendor  # noqa: E402
from app.models.vendor_assignment import VendorAssignment  # noqa: E402
from app.models.vessel import Vessel  # noqa: E402

PASSWORD = "Str0ng!Passw0rd"


@pytest.fixture()
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        login_limiter.clear()
        ip_limiter.clear()


@pytest.fixture()
def client(db):
    # No `with` block: lifespan (create_all + seeding) is handled by the db fixture.
    return TestClient(app)


@pytest.fixture()
def world(db):
    """Two tenants (ORG_A / ORG_B), two vendor companies, one defect per tenant."""
    init_roles(db)
    roles = {r.role_name: r.role_id for r in db.query(Role).all()}
    pw = hash_password(PASSWORD)

    vendor_x = Vendor(name="Vendor X", email="x@vendor.test", phone="+100000001", address="X st")
    vendor_y = Vendor(name="Vendor Y", email="y@vendor.test", phone="+100000002", address="Y st")
    db.add_all([vendor_x, vendor_y])
    db.flush()

    def mk_user(key, role, org=None, vendor_id=None):
        u = User(name=key, email=f"{key}@test.example", password_hash=pw, role_id=roles[role],
                 organisation=org, vendor_id=vendor_id)
        db.add(u)
        return u

    users = {
        "admin": mk_user("admin", "Admin", "SYSTEM"),
        "guarantee": mk_user("guarantee", "GuaranteeDept", "SHIPYARD"),
        "overseer_a": mk_user("overseer_a", "OverseeingTeam", "ORG_A"),
        "overseer_a2": mk_user("overseer_a2", "OverseeingTeam", "ORG_A"),
        "overseer_b": mk_user("overseer_b", "OverseeingTeam", "ORG_B"),
        "vendor_x": mk_user("vendor_x", "Vendor", vendor_id=vendor_x.vendor_id),
        "vendor_y": mk_user("vendor_y", "Vendor", vendor_id=vendor_y.vendor_id),
    }
    db.flush()

    today = date.today()
    vessel_a = Vessel(series_name="Alpha", shipyard_yard_number=101, delivery_date=today - timedelta(days=300),
                      status="Delivered", date_till_guarantee_period=today + timedelta(days=30), organisation="ORG_A")
    vessel_b = Vessel(series_name="Bravo", shipyard_yard_number=202, delivery_date=today - timedelta(days=800),
                      status="Delivered", date_till_guarantee_period=today - timedelta(days=10), organisation="ORG_B")
    eq_type = EquipmentMaster(name="Main Engine", manufacturer="MAN", model_no="ME-1")
    db.add_all([vessel_a, vessel_b, eq_type])
    db.flush()

    equip_a = Equipment(vessel_id=vessel_a.vessel_id, vendor_id=vendor_x.vendor_id,
                        equipment_type_id=eq_type.equipment_type_id, serial_no="A-1")
    equip_b = Equipment(vessel_id=vessel_b.vessel_id, vendor_id=vendor_y.vendor_id,
                        equipment_type_id=eq_type.equipment_type_id, serial_no="B-1")
    db.add_all([equip_a, equip_b])
    db.flush()

    defect_a = Defect(vessel_id=vessel_a.vessel_id, equipment_id=equip_a.equipment_id,
                      description="Cooling pump leak", status="ASSIGNED", created_at=today)
    defect_b = Defect(vessel_id=vessel_b.vessel_id, equipment_id=equip_b.equipment_id,
                      description="Radar fault", status="OPEN", created_at=today)
    db.add_all([defect_a, defect_b])
    db.flush()
    db.add(VendorAssignment(defect_id=defect_a.defect_id, vendor_id=vendor_x.vendor_id,
                            vessel_id=vessel_a.vessel_id, assigned_by=users["guarantee"].user_id))
    db.commit()

    return {
        "users": users,
        "roles": roles,
        "vendor_x": vendor_x, "vendor_y": vendor_y,
        "vessel_a": vessel_a, "vessel_b": vessel_b,
        "equip_a": equip_a, "equip_b": equip_b,
        "eq_type": eq_type,
        "defect_a": defect_a, "defect_b": defect_b,
    }


@pytest.fixture()
def auth(world):
    """auth('overseer_a') -> Authorization header for that user."""
    def _headers(key: str) -> dict:
        return {"Authorization": f"Bearer {create_access_token(world['users'][key].user_id)}"}
    return _headers
