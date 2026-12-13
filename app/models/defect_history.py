from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.db.base_class import Base


class DefectHistory(Base):
    __tablename__ = "defect_history"

    history_id = Column(Integer, primary_key=True, index=True)

    defect_id = Column(Integer, ForeignKey("defect.defect_id"), index=True)
    changed_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)

    action = Column(String(50))
    old_value = Column(String(255), nullable=True)
    new_value = Column(String(255), nullable=True)

    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
