"""Seed demo data for trying the UI locally. NEVER run against a real database.

    python -m scripts.seed_demo        (uses DATABASE_URL / SECRET_KEY from .env)

All demo accounts use the password printed at the end.
"""
import sys

from app.core.config import settings

if settings.is_production:
    sys.exit("Refusing to seed demo data with APP_ENV=production")

from datetime import date, timedelta
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.db.seed import init_roles
from app.core.security import hash_password
from app.models.role import Role
from app.models.user import User
from app.models.vendor import Vendor
from app.models.vessel import Vessel
from app.models.equipment_master import EquipmentMaster
from app.models.equipment import Equipment
from app.models.defect import Defect

Base.metadata.create_all(bind=engine)
db = SessionLocal()
init_roles(db)
roles = {r.role_name: r.role_id for r in db.query(Role)}
pw = hash_password("Demo!Passw0rd1")
vx = Vendor(name="Wartsila Services", email="svc@vendor.example.com", phone="+44 20 0000 0001", address="Dock Rd")
vy = Vendor(name="Kongsberg Maritime", email="km@vendor.example.com", phone="+47 0000 0002", address="Kongsberg")
db.add_all([vx, vy]); db.flush()
for email, role, org, vid in [("admin@d448.example.com", "Admin", "SYSTEM", None), ("gd@d448.example.com", "GuaranteeDept", "SHIPYARD", None),
                              ("ot@d448.example.com", "OverseeingTeam", "NAVY_EAST", None), ("ot2@d448.example.com", "OverseeingTeam", "NAVY_WEST", None),
                              ("vendor@d448.example.com", "Vendor", None, vx.vendor_id)]:
    db.add(User(name=email.split("@")[0].upper(), email=email, password_hash=pw, role_id=roles[role], organisation=org, vendor_id=vid))
t = date.today()
a = Vessel(series_name="INS Alpha", shipyard_yard_number=101, delivery_date=t - timedelta(days=330), status="Delivered", date_till_guarantee_period=t + timedelta(days=35), organisation="NAVY_EAST")
b = Vessel(series_name="INS Bravo", shipyard_yard_number=202, delivery_date=t - timedelta(days=100), status="Delivered", date_till_guarantee_period=t + timedelta(days=265), organisation="NAVY_WEST")
me_ = EquipmentMaster(name="Main Engine", manufacturer="Wartsila", model_no="W31")
rd = EquipmentMaster(name="Navigation Radar", manufacturer="Kongsberg", model_no="K-R9")
db.add_all([a, b, me_, rd]); db.flush()
ea = Equipment(vessel_id=a.vessel_id, vendor_id=vx.vendor_id, equipment_type_id=me_.equipment_type_id, serial_no="ME-0001")
eb = Equipment(vessel_id=b.vessel_id, vendor_id=vy.vendor_id, equipment_type_id=rd.equipment_type_id, serial_no="RD-0042")
db.add_all([ea, eb]); db.flush()
db.add_all([Defect(vessel_id=a.vessel_id, equipment_id=ea.equipment_id, description="Lube oil cooler leaking at inlet flange", status="OPEN", created_at=t),
            Defect(vessel_id=b.vessel_id, equipment_id=eb.equipment_id, description="Radar display freezes intermittently", status="OPEN", created_at=t)])
db.commit()
print("Seeded demo data. Accounts (password Demo!Passw0rd1): admin, gd, ot, ot2, vendor @d448.example.com")
