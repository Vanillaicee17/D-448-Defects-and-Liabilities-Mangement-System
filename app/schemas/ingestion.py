"""Schemas for the document-ingestion pipeline (PDF / email / form -> structured defect report)."""
import re
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_text(max_len: int):
    """Coerce scalars to str, strip control chars, collapse empties to None, cap length.

    LLM output is untrusted: numbers come back as ints, strings can contain
    control characters, and values can be arbitrarily long.
    """

    def _validator(v: Any) -> Optional[str]:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (str, int, float)):
            return None
        s = _CONTROL_CHARS.sub("", str(v)).strip()
        if not s or s.lower() in {"null", "none", "n/a"}:
            return None
        return s[:max_len]

    return BeforeValidator(_validator)


ShortText = Annotated[Optional[str], _clean_text(200)]
LongText = Annotated[Optional[str], _clean_text(4000)]


class Officer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    remarks: LongText = None
    name: ShortText = None
    rank: ShortText = None
    number: ShortText = None


class GuaranteeOfficer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: ShortText = None
    grade: ShortText = None
    employee_number: ShortText = None


class DefectExtraction(BaseModel):
    """Fields of a vessel guarantee-defect report.

    This exact schema is passed to the LLM as a JSON-schema constrained output
    format. `confidence_score` is deliberately NOT part of it: model
    self-reported confidence is unreliable, so confidence is computed in code.
    """

    model_config = ConfigDict(extra="ignore")

    vessel_name: ShortText = None
    delivery_date: ShortText = None
    shipyard_yard_number: ShortText = None
    guarantee_period_end_date: ShortText = None

    guarantee_defect_number: ShortText = None
    department: ShortText = None
    system_equipment: ShortText = None
    subsystem_subassembly: ShortText = None

    defect_description: LongText = None
    assistance_required: LongText = None
    spares_required: LongText = None

    hod: Optional[Officer] = None
    ship_commanding_officer: Optional[Officer] = None
    overseeing_team: Optional[Officer] = None
    guarantee_department: Optional[GuaranteeOfficer] = None


class DefectReportForm(DefectExtraction):
    """Manually entered report: unknown fields are rejected rather than ignored."""

    model_config = ConfigDict(extra="forbid")


class EmailIngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(max_length=500)
    body: str = Field(max_length=50_000)
    # base64-encoded PDFs; per-file decoded size is checked separately.
    attachments: list[Annotated[str, Field(max_length=15_000_000)]] = Field(default_factory=list)


class FormIngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: DefectReportForm


class IngestionResult(BaseModel):
    """Extraction is always a *draft*: a human reviews it before a defect is created."""

    status: Literal["success", "needs_review", "failed"]
    confidence_score: float = Field(ge=0.0, le=1.0)
    review_required: bool
    extracted_fields: DefectExtraction
    warnings: list[str] = Field(default_factory=list)
