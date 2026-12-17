from tests.conftest import make_pdf


def upload(client, name, data, mime="application/octet-stream"):
    return client.post("/api/documents", files={"file": (name, data, mime)})


def test_upload_pdf_creates_document(client, pdf_bytes):
    r = upload(client, "invoice.pdf", pdf_bytes, "application/pdf")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "UPLOADED"
    assert body["original_filename"] == "invoice.pdf"
    assert body["mime_type"] == "application/pdf"
    assert len(body["sha256"]) == 64


def test_upload_png_and_jpg_names(client, png_bytes):
    assert upload(client, "scan.PNG", png_bytes).status_code == 201


def test_duplicate_returns_409_with_existing_id(client, pdf_bytes):
    first = upload(client, "a.pdf", pdf_bytes).json()
    r = upload(client, "renamed.pdf", pdf_bytes)
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "DUPLICATE_DOCUMENT"
    assert err["details"]["existing_id"] == first["id"]


def test_rejects_disallowed_extension(client):
    r = upload(client, "evil.exe", b"MZ\x90\x00")
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_rejects_extension_mismatch(client, png_bytes):
    r = upload(client, "fake.pdf", png_bytes)
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "FILE_TYPE_MISMATCH"


def test_rejects_text_renamed_as_pdf(client):
    r = upload(client, "notes.pdf", b"just some text, not a pdf")
    assert r.status_code == 415


def test_rejects_empty_file(client):
    r = upload(client, "empty.pdf", b"")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "EMPTY_FILE"


def test_rejects_file_over_10mb(client):
    big = b"%PDF-1.7\n" + b"0" * (10 * 1024 * 1024 + 1)
    r = upload(client, "big.pdf", big)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_stored_name_is_uuid_not_original(client, pdf_bytes, tmp_path):
    from app.config import get_settings
    from app.db.models import Document
    from app.db.session import SessionLocal

    doc_id = upload(client, "../../etc/passwd.pdf", pdf_bytes).json()["id"]
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        assert doc.stored_path == f"documents/{doc_id}.pdf"
        assert doc.original_filename == "passwd.pdf"
        assert (get_settings().storage_dir / doc.stored_path).is_file()


def test_list_filter_and_pagination(client):
    for i in range(3):
        upload(client, f"inv{i}.pdf", make_pdf(f"Invoice {i}"))
    r = client.get("/api/documents", params={"page_size": 2})
    body = r.json()
    assert body["total"] == 3 and len(body["items"]) == 2
    assert client.get("/api/documents", params={"q": "inv1"}).json()["total"] == 1
    assert client.get("/api/documents", params={"status": "PARSE_FAILED"}).json()["total"] == 0


def test_get_download_and_delete(client, pdf_bytes):
    doc_id = upload(client, "a.pdf", pdf_bytes).json()["id"]
    assert client.get(f"/api/documents/{doc_id}").json()["id"] == doc_id
    f = client.get(f"/api/documents/{doc_id}/file")
    assert f.status_code == 200 and f.content == pdf_bytes
    assert client.delete(f"/api/documents/{doc_id}").status_code == 204
    r = client.get(f"/api/documents/{doc_id}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_dashboard_counts_are_real(client, pdf_bytes):
    empty = client.get("/api/stats/dashboard").json()
    assert empty["total_documents"] == 0 and empty["average_processing_seconds"] is None
    upload(client, "a.pdf", pdf_bytes)
    stats = client.get("/api/stats/dashboard").json()
    assert stats["total_documents"] == 1 and stats["processed"] == 1
    assert stats["field_accuracy"] is None
    assert len(stats["recent_documents"]) == 1


def test_health(client):
    assert client.get("/api/health").json()["database"] is True
