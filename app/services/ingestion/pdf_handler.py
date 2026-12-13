"""PDF text extraction: pypdf for digital PDFs, OCR fallback for scans.

Untrusted-file hardening: encrypted PDFs, too many pages and oversized pages
(decompression-bomb style rasterisation) are rejected before any OCR runs.
"""
import io
import logging
from typing import Dict

from pypdf import PdfReader

from app.core.config import settings

logger = logging.getLogger(__name__)

# Upper bound on rendered pixels per page (A4 at 300 DPI is ~8.7 MP).
MAX_PAGE_PIXELS = 40_000_000


class IngestionError(ValueError):
    """Client-safe error: the message may be returned to the caller."""


class PDFHandler:
    def __init__(self, ocr_service=None):
        self._ocr_service = ocr_service

    @property
    def ocr_service(self):
        if self._ocr_service is None:
            from app.services.ingestion.ocr_service import OCRService  # heavy, load lazily

            self._ocr_service = OCRService()
        return self._ocr_service

    def process_pdf(self, file_bytes: bytes) -> Dict:
        reader = self._open(file_bytes)
        text = self._extract_text(reader)

        if self._is_text_meaningful(text):
            logger.info("Digital PDF detected (pypdf)")
            return {"text": text.strip(), "confidence": 1.0}

        logger.info("Scanned PDF detected (OCR)")
        self._check_render_size(reader)
        images = self._convert_pdf_to_images(file_bytes, len(reader.pages))
        return self.ocr_service.extract_text_from_images(images)

    # ------------------------------------------------------------------

    def _open(self, file_bytes: bytes) -> PdfReader:
        if not file_bytes.startswith(b"%PDF-"):
            raise IngestionError("File is not a valid PDF")
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            page_count = len(reader.pages)
        except Exception:
            raise IngestionError("Could not parse PDF")
        if reader.is_encrypted:
            raise IngestionError("Encrypted PDFs are not supported")
        if page_count == 0:
            raise IngestionError("PDF has no pages")
        if page_count > settings.max_pdf_pages:
            raise IngestionError(f"PDF exceeds the {settings.max_pdf_pages}-page limit")
        return reader

    @staticmethod
    def _extract_text(reader: PdfReader) -> str:
        parts = []
        for page_num, page in enumerate(reader.pages):
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                logger.warning("Failed to extract text from page %d", page_num)
        return "\n".join(parts)

    @staticmethod
    def _is_text_meaningful(text: str) -> bool:
        cleaned = (text or "").strip()
        if len(cleaned) < 50:
            return False
        return sum(c.isalnum() for c in cleaned) / len(cleaned) >= 0.3

    @staticmethod
    def _check_render_size(reader: PdfReader) -> None:
        dpi = settings.ocr_dpi
        for page in reader.pages:
            w_in = float(page.mediabox.width) / 72
            h_in = float(page.mediabox.height) / 72
            if w_in * h_in * dpi * dpi > MAX_PAGE_PIXELS:
                raise IngestionError("PDF page dimensions are too large to OCR")

    @staticmethod
    def _convert_pdf_to_images(file_bytes: bytes, page_count: int):
        from pdf2image import convert_from_bytes
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = MAX_PAGE_PIXELS
        try:
            return convert_from_bytes(
                file_bytes,
                dpi=settings.ocr_dpi,
                fmt="png",
                first_page=1,
                last_page=min(page_count, settings.max_pdf_pages),
                timeout=settings.ocr_timeout_s,
            )
        except Exception:
            logger.exception("PDF rasterisation failed")
            raise IngestionError("Could not render PDF for OCR")
