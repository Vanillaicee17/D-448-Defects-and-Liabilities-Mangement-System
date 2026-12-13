"""Document ingestion endpoints. Output is a draft for human review; nothing is persisted."""
import asyncio
from functools import lru_cache

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.core.auth import required_roles
from app.core.config import settings
from app.core.roles import RoleName
from app.schemas.ingestion import EmailIngestionRequest, FormIngestionRequest, IngestionResult
from app.services.ingestion.orchestrator import IngestionOrchestrator
from app.services.ingestion.pdf_handler import IngestionError

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])

# Only the teams that raise/triage defects may submit documents (vendors/admins can't).
can_ingest = required_roles([RoleName.OVERSEEING, RoleName.GUARANTEE])

# OCR + LLM are CPU/GPU heavy: bound concurrent jobs so a burst of uploads can't starve the API.
_slots = asyncio.Semaphore(settings.max_concurrent_ingestions)


@lru_cache(maxsize=1)
def get_orchestrator() -> IngestionOrchestrator:
    # Created lazily (not at import time) so OCR/LLM clients load only when first needed.
    return IngestionOrchestrator()


async def _run(fn, *args):
    async with _slots:
        try:
            # Blocking OCR/LLM work runs in a worker thread instead of freezing the event loop.
            return await run_in_threadpool(fn, *args)
        except IngestionError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/pdf", response_model=IngestionResult)
async def ingest_pdf(
    file: UploadFile = File(...),
    user=Depends(can_ingest),
    orchestrator: IngestionOrchestrator = Depends(get_orchestrator),
):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="File too large")
    if not data.startswith(b"%PDF-"):  # verify content, not just the extension
        raise HTTPException(status_code=400, detail="File is not a valid PDF")

    return await _run(orchestrator.process_pdf, data)


@router.post("/email", response_model=IngestionResult)
async def ingest_email(
    payload: EmailIngestionRequest,
    user=Depends(can_ingest),
    orchestrator: IngestionOrchestrator = Depends(get_orchestrator),
):
    return await _run(orchestrator.process_email, payload.subject, payload.body, payload.attachments)


@router.post("/form", response_model=IngestionResult)
def ingest_form(
    payload: FormIngestionRequest,
    user=Depends(can_ingest),
    orchestrator: IngestionOrchestrator = Depends(get_orchestrator),
):
    return orchestrator.process_form(payload.data)
