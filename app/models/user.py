from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    password_hash = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    # Not unique: many users belong to the same organisation.
    organisation = Column(String(100), nullable=True)

    role_id = Column(Integer, ForeignKey("role.role_id"), nullable=False)
    role = relationship("Role", lazy="joined")

    # Users with the Vendor role act on behalf of a vendor company.
    vendor_id = Column(Integer, ForeignKey("vendor.vendor_id"), nullable=True)
    vendor = relationship("Vendor")
