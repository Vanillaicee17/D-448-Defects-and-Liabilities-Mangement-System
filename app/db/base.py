# Import every model so Base.metadata knows about all tables.
from app.db.base_class import Base  # noqa: F401
from app.models.role import Role  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.vessel import Vessel  # noqa: F401
from app.models.vendor import Vendor  # noqa: F401
from app.models.equipment_master import EquipmentMaster  # noqa: F401
from app.models.equipment import Equipment  # noqa: F401
from app.models.defect import Defect  # noqa: F401
from app.models.defect_history import DefectHistory  # noqa: F401
from app.models.vendor_assignment import VendorAssignment  # noqa: F401
