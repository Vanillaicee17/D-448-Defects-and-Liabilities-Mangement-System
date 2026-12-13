from datetime import date

from sqlalchemy import Column, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class Defect(Base):
    __tablename__ = "defect"

    defect_id = Column(Integer, primary_key=True, index=True)

    vessel_id = Column(Integer, ForeignKey("vessel.vessel_id"), nullable=False, index=True)
    equipment_id = Column(Integer, ForeignKey("equipment.equipment_id"), nullable=False, index=True)

    description = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="OPEN", index=True)
    created_at = Column(Date, default=date.today)
    cost_to_shipyard = Column(Integer)
    date_of_liquidation = Column(Date)

    vessel = relationship("Vessel")
    equipment = relationship("Equipment")
