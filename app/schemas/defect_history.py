from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class DefectHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    history_id: int
    defect_id: int
    changed_by: Optional[int] = None
    action: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    timestamp: datetime
