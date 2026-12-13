import base64

import pytest

from app.api.ingestion import get_orchestrator
from app.main import app
from app.services.ingestion.llm_service import LLMService
from app.services.ingestion.orchestrator import IngestionOrchestrator
from app.services.ingestion.pdf_handler import PDFHandler
from tests.fakes import FakeLLM
from tests.test_llm_extraction import DOC, GOOD


def make_pdf(text: str) -> bytes:
    """Minimal valid single-page PDF with a text layer."""
    lines = text.replace("(", "").replace(")", "").splitlines()
    ops = "BT /F1 10 Tf 40 780 Td 14 TL " + " ".join(f"({ln}) '" for ln in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{off:010d} 00000 n \n" for off in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


@pytest.fixture()
def fake_llm():
    fake = FakeLLM(GOOD)
    app.dependency_overrides[get_orchestrator] = lambda: IngestionOrchestrator(
        pdf_handler=PDFHandler(ocr_service=object()), llm_service=LLMService(client=fake))
    yield fake
    app.dependency_overrides.pop(get_orchestrator, None)


def upload(client, headers, content, name="report.pdf"):
    return client.post("/ingestion/pdf", headers=headers, files={"file": (name, content, "application/pdf")})


def test_pdf_ingestion_end_to_end(client, auth, fake_llm):
    r = upload(client, auth("overseer_a"), make_pdf(DOC))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success"
    assert body["extracted_fields"]["guarantee_defect_number"] == "GD-2024-17"
    # The text the model saw came from the PDF's text layer.
    assert "GD-2024-17" in fake_llm.calls[0]["messages"][1]["content"]


def test_vendor_cannot_ingest(client, auth, fake_llm):
    assert upload(client, auth("vendor_x"), make_pdf(DOC)).status_code == 403


def test_unauthenticated_cannot_ingest(client, world, fake_llm):
    assert client.post("/ingestion/pdf", files={"file": ("a.pdf", make_pdf(DOC))}).status_code == 401


def test_wrong_extension_is_400_not_500(client, auth, fake_llm):
    # Regression: HTTPException(400) was caught by `except Exception` and turned into a 500.
    assert upload(client, auth("overseer_a"), b"hello", name="evil.exe").status_code == 400


def test_pdf_extension_but_not_pdf_content(client, auth, fake_llm):
    r = upload(client, auth("overseer_a"), b"MZ\x90\x00 not a pdf")
    assert r.status_code == 400 and r.json()["detail"] == "File is not a valid PDF"


def test_oversized_upload_rejected(client, auth, fake_llm, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "max_upload_bytes", 1024)
    assert upload(client, auth("overseer_a"), b"%PDF-1.4" + b"0" * 2048).status_code == 413


def test_too_many_pages_rejected(client, auth, fake_llm, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "max_pdf_pages", 0)
    r = upload(client, auth("overseer_a"), make_pdf(DOC))
    assert r.status_code == 400 and "page limit" in r.json()["detail"]


def test_corrupt_pdf_error_does_not_leak_internals(client, auth, fake_llm):
    r = upload(client, auth("overseer_a"), b"%PDF-1.4 garbage garbage")
    assert r.status_code == 400
    assert r.json()["detail"] in {"Could not parse PDF", "PDF has no pages"}
    assert "Traceback" not in r.text


def test_email_ingestion_with_attachment(client, auth, fake_llm):
    att = base64.b64encode(make_pdf(DOC)).decode()
    r = client.post("/ingestion/email", headers=auth("guarantee"),
                    json={"subject": "Defect report", "body": "See attached.", "attachments": [att]})
    assert r.status_code == 200 and r.json()["extracted_fields"]["vessel_name"] == "INS Alpha"


def test_email_rejects_invalid_base64(client, auth, fake_llm):
    r = client.post("/ingestion/email", headers=auth("guarantee"),
                    json={"subject": "s", "body": "b", "attachments": ["!!!not-base64!!!"]})
    assert r.status_code == 400


def test_email_attachment_count_limited(client, auth, fake_llm):
    att = base64.b64encode(make_pdf(DOC)).decode()
    r = client.post("/ingestion/email", headers=auth("guarantee"),
                    json={"subject": "s", "body": "b", "attachments": [att] * 6})
    assert r.status_code == 400


def test_form_ingestion_validates_fields(client, auth, fake_llm):
    ok = client.post("/ingestion/form", headers=auth("overseer_a"),
                     json={"data": {"vessel_name": "INS Alpha", "defect_description": "Leak"}})
    assert ok.status_code == 200 and ok.json()["confidence_score"] == 1.0
    bad = client.post("/ingestion/form", headers=auth("overseer_a"),
                      json={"data": {"vessel_name": "x", "is_admin": True}})
    assert bad.status_code == 422
