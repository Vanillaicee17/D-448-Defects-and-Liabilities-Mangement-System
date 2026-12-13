from datetime import date

from sqlalchemy import Column, Date, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class VendorAssignment(Base):
    __tablename__ = "vendor_assignment"

    assignment_id = Column(Integer, primary_key=True, index=True)
    # References the vendor *company*; vendor users are linked via User.vendor_id.
    vendor_id = Column(Integer, ForeignKey("vendor.vendor_id"), nullable=False, index=True)

    # unique: a defect can only be assigned once (prevents double-assignment races).
    defect_id = Column(Integer, ForeignKey("defect.defect_id"), nullable=False, unique=True)
    vessel_id = Column(Integer, ForeignKey("vessel.vessel_id"))
    assigned_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)

    assignment_date = Column(Date, default=date.today)
    status = Column(String(100))

    defect = relationship("Defect")
    vessel = relationship("Vessel")
    vendor = relationship("Vendor")
