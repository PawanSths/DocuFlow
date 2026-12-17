from tests.conftest import FakeOcrEngine, make_pdf
from tests.test_parsing import LONG_TEXT


def upload(client, name, data):
    r = client.post("/api/documents", files={"file": (name, data, "application/octet-stream")})
    assert r.status_code == 201, r.text
    return r.json()


def test_digital_pdf_is_parsed_and_extracted(client):
    doc = upload(client, "digital.pdf", make_pdf(LONG_TEXT))
    assert doc["latest_run_id"]
    run = client.get(f"/api/runs/{doc['latest_run_id']}").json()
    assert run["status"] == "VALIDATED" and run["parse_method"] == "pdf_text" and run["page_count"] == 1
    assert run["parse_seconds"] is not None and run["error_message"] is None
    text = client.get(f"/api/runs/{run['id']}/text").json()
    assert "INV-2026-001" in text["full_text"]
    assert text["pages"][0]["lines"][0]["bbox"]
    detail = client.get(f"/api/documents/{doc['id']}").json()
    assert detail["status"] == "VALIDATED" and detail["page_count"] == 1


def test_scanned_png_is_parsed_via_ocr_and_extracted(client, png_bytes):
    doc = upload(client, "scan.png", png_bytes)
    run = client.get(f"/api/runs/{doc['latest_run_id']}").json()
    assert run["status"] == "VALIDATED" and run["parse_method"] == "ocr" and run["ocr_engine"] == "rapidocr"
    img = client.get(f"/api/documents/{doc['id']}/pages/1.png")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert client.get(f"/api/documents/{doc['id']}/pages/2.png").status_code == 404


def test_broken_pdf_is_parse_failed_with_message(client):
    doc = upload(client, "broken.pdf", b"%PDF-1.4\n%garbage that is not a pdf body")
    detail = client.get(f"/api/documents/{doc['id']}").json()
    assert detail["status"] == "PARSE_FAILED"
    assert detail["error_message"].startswith("Cannot open PDF")
    run = client.get(f"/api/runs/{doc['latest_run_id']}").json()
    assert run["status"] == "PARSE_FAILED" and run["finished_at"] is not None
    assert client.get(f"/api/runs/{run['id']}/text").status_code == 404


def test_blank_scan_is_parse_failed(client, monkeypatch, png_bytes):
    from app.processing import ocr
    monkeypatch.setattr(ocr, "_engine", FakeOcrEngine(lines=[]))
    doc = upload(client, "blank.png", png_bytes)
    detail = client.get(f"/api/documents/{doc['id']}").json()
    assert detail["status"] == "PARSE_FAILED" and "No text found" in detail["error_message"]


def test_unexpected_crash_is_recorded_not_stuck(client, monkeypatch):
    from app.services import pipeline

    def boom(*a, **k):
        raise RuntimeError("disk exploded")
    monkeypatch.setattr(pipeline, "parse_document", boom)
    doc = upload(client, "a.pdf", make_pdf(LONG_TEXT))
    detail = client.get(f"/api/documents/{doc['id']}").json()
    assert detail["status"] == "PARSE_FAILED" and "disk exploded" in detail["error_message"]


def test_reprocess_creates_new_run(client):
    doc = upload(client, "a.pdf", make_pdf(LONG_TEXT))
    r = client.post(f"/api/documents/{doc['id']}/process")
    assert r.status_code == 202
    runs = client.get(f"/api/documents/{doc['id']}/runs").json()
    assert len(runs) == 2 and runs[0]["id"] == r.json()["id"]
    assert all(run["status"] == "VALIDATED" for run in runs)


def test_interrupted_runs_marked_failed_on_startup(client):
    from app.db.models import Document
    from app.db.session import SessionLocal
    from app.services.pipeline import fail_interrupted_runs

    doc = upload(client, "a.pdf", make_pdf(LONG_TEXT))
    with SessionLocal() as db:
        d = db.get(Document, doc["id"])
        d.status = d.runs[-1].status = "PARSING"
        d.runs[-1].finished_at = None
        db.commit()
    fail_interrupted_runs()
    detail = client.get(f"/api/documents/{doc['id']}").json()
    assert detail["status"] == "PARSE_FAILED" and "restart" in detail["error_message"]


def test_unknown_run_404(client):
    r = client.get("/api/runs/does-not-exist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
