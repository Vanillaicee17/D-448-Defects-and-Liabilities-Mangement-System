"""Ingestion orchestration: PDF / email / form -> reviewed-draft defect report.

Results are drafts only: nothing is written to the database here. A human reviews
the extracted fields and then creates the defect via POST /defects.
"""
import base64
import binascii
import logging
from typing import Dict, List, Optional

from app.core.config import settings
from app.schemas.ingestion import DefectExtraction, DefectReportForm, IngestionResult
from app.services.ingestion.llm_service import LLMService, compute_confidence
from app.services.ingestion.pdf_handler import IngestionError, PDFHandler

logger = logging.getLogger(__name__)


class IngestionOrchestrator:
    def __init__(self, pdf_handler: Optional[PDFHandler] = None, llm_service: Optional[LLMService] = None):
        self.pdf_handler = pdf_handler or PDFHandler()
        self.llm_service = llm_service or LLMService()

    # ------------------------------------------------------------------ PDF

    def process_pdf(self, file_bytes: bytes) -> Dict:
        extraction = self.pdf_handler.process_pdf(file_bytes)  # IngestionError -> 400 in the router
        return self._extract(extraction["text"], extraction["confidence"], [])

    # ---------------------------------------------------------------- Email

    def process_email(self, subject: str, body: str, attachments: List[str]) -> Dict:
        if len(attachments) > settings.max_email_attachments:
            raise IngestionError(f"At most {settings.max_email_attachments} attachments are allowed")

        parts = [f"Subject: {subject}", body]
        confidences: list[float] = []
        warnings: list[str] = []

        for idx, encoded in enumerate(attachments, start=1):
            try:
                file_bytes = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                raise IngestionError(f"Attachment {idx} is not valid base64")
            if len(file_bytes) > settings.max_upload_bytes:
                raise IngestionError(f"Attachment {idx} exceeds the upload size limit")

            try:
                extracted = self.pdf_handler.process_pdf(file_bytes)
            except IngestionError as exc:
                warnings.append(f"Attachment {idx} skipped: {exc}")
                continue
            parts.append(extracted["text"])
            confidences.append(extracted["confidence"])

        # Email body is typed text (confidence 1.0); attachments contribute their OCR quality.
        text_conf = (1.0 + sum(confidences)) / (1 + len(confidences))
        return self._extract("\n\n".join(parts), text_conf, warnings)

    # ----------------------------------------------------------------- Form

    def process_form(self, form: DefectReportForm) -> Dict:
        # Already validated by the schema; no OCR/LLM involved.
        fields = DefectExtraction.model_validate(form.model_dump())
        return IngestionResult(
            status="success",
            confidence_score=1.0,
            review_required=False,
            extracted_fields=fields,
        ).model_dump()

    # ------------------------------------------------------------- helpers

    def _extract(self, text: str, text_confidence: float, warnings: list[str]) -> Dict:
        outcome = self.llm_service.extract_structured_data(text)
        warnings = warnings + outcome.warnings

        if not outcome.ok:
            return IngestionResult(
                status="failed",
                confidence_score=0.0,
                review_required=True,
                extracted_fields=DefectExtraction(),
                warnings=warnings,
            ).model_dump()

        dropped = sum(w.startswith("Dropped ") for w in outcome.warnings)
        confidence = compute_confidence(text_confidence, outcome.fields, dropped)
        review_required = confidence < settings.review_threshold or dropped > 0

        return IngestionResult(
            status="needs_review" if review_required else "success",
            confidence_score=confidence,
            review_required=review_required,
            extracted_fields=outcome.fields,
            warnings=warnings,
        ).model_dump()
