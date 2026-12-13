from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class Equipment(Base):
    __tablename__ = "equipment"

    equipment_id = Column(Integer, primary_key=True, index=True)
    equipment_type_id = Column(Integer, ForeignKey("equipment_master.equipment_type_id"), nullable=False)

    vessel_id = Column(Integer, ForeignKey("vessel.vessel_id"), nullable=False, index=True)
    vendor_id = Column(Integer, ForeignKey("vendor.vendor_id"), nullable=False)
    serial_no = Column(String(100))

    vessel = relationship("Vessel")
    vendor = relationship("Vendor")
    equipment_type = relationship("EquipmentMaster")
