"""Review, corrections, approve/reject, exports, and the full integration test."""
import csv
import io

from sqlalchemy import select

from app.db.models import ExtractedField
from app.db.session import SessionLocal
from tests.conftest import make_invoice_pdf


def process(client, total="1,180.00", name="inv.pdf", extra=()):
    r = client.post("/api/documents", files={"file": (name, make_invoice_pdf(total=total, extra_lines=extra),
                                                      "application/pdf")})
    assert r.status_code == 201, r.text
    doc = client.get(f"/api/documents/{r.json()['id']}").json()
    assert doc["status"] == "VALIDATED", doc["error_message"]
    return doc


def field(detail, path):
    return next(f for f in detail["fields"] if f["path"] == path)


def test_full_flow_upload_to_export(client):
    """upload -> parse -> extract -> validate -> review edit -> approve -> export JSON"""
    doc = process(client, total="1,280.00")  # printed total is wrong: 1000 + 180 = 1180
    inv_id = doc["invoice_id"]
    detail = client.get(f"/api/invoices/{inv_id}").json()
    assert detail["validation_status"] == "INVALID" and detail["review_status"] == "PENDING"
    total = field(detail, "total_amount")
    assert total["value"] == "1280" and total["evidence"]["match_type"] == "exact"
    assert total["evidence"]["page_number"] == 1 and len(total["evidence"]["bbox"]) == 4
    assert [i["rule_code"] for i in total["issues"]] == ["TOTAL_MISMATCH"]
    assert total["issues"][0]["expected_value"] == "1180.00"
    assert detail["pages"][0]["width"] > 0 and len(detail["line_items"]) == 2

    blocked = client.post(f"/api/invoices/{inv_id}/approve", json={})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "UNRESOLVED_ERRORS"

    fixed = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "total_amount", "value": "1180.00"}])
    assert fixed.status_code == 200, fixed.text
    body = fixed.json()
    assert body["validation_status"] == "VALID" and body["issues"] == []
    t = field(body, "total_amount")
    assert t["value"] == "1180" and t["source"] == "human" and t["verified"] and t["original_value"] == "1280"

    approved = client.post(f"/api/invoices/{inv_id}/approve", json={}).json()
    assert approved["review_status"] == "APPROVED" and approved["reviewed_at"]

    exported = client.get(f"/api/export/invoices/{inv_id}.json")
    assert exported.status_code == 200 and "attachment" in exported.headers["content-disposition"]
    data = exported.json()
    assert data["fields"]["total_amount"] == "1180" and data["review_status"] == "APPROVED"
    assert data["fields"]["invoice_number"] == "GX-2026-0042" and len(data["line_items"]) == 2
    assert data["validation_status"] == "VALID" and data["open_issues"] == []

    corrections = client.get(f"/api/invoices/{inv_id}/corrections").json()
    assert [(c["field_path"], c["previous_value"], c["new_value"], c["action"]) for c in corrections] == [
        ("total_amount", "1280", "1180", "edit")]
    assert corrections[0]["previous_source"] == "rule_based"
    with SessionLocal() as db:  # the extractor's original answer is kept unchanged
        rows = db.scalars(select(ExtractedField).where(ExtractedField.field_path == "total_amount")).all()
        assert sorted((r.source, r.normalized_value) for r in rows) == [("human", "1180"), ("rule_based", "1280")]


def test_force_approve_and_reject(client):
    inv_id = process(client, total="1,280.00")["invoice_id"]
    forced = client.post(f"/api/invoices/{inv_id}/approve", json={"force": True}).json()
    assert forced["review_status"] == "APPROVED" and forced["validation_status"] == "INVALID"
    assert client.post(f"/api/invoices/{inv_id}/reject", json={"reason": ""}).status_code == 422
    rejected = client.post(f"/api/invoices/{inv_id}/reject", json={"reason": "Duplicate of GX-41"}).json()
    assert rejected["review_status"] == "REJECTED" and rejected["reject_reason"] == "Duplicate of GX-41"


def test_edit_validation_noop_and_back_to_pending(client):
    inv_id = process(client)["invoice_id"]
    assert client.post(f"/api/invoices/{inv_id}/approve", json={}).json()["review_status"] == "APPROVED"
    bad = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "invoice_date", "value": "31/02/2026"}])
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "INVALID_VALUE"
    unknown = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "ceo_name", "value": "x"}])
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "INVALID_FIELD_PATH"
    same = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "subtotal", "value": "1,000.00"}])
    assert same.json()["review_status"] == "APPROVED"  # identical value is not a correction
    assert client.get(f"/api/invoices/{inv_id}/corrections").json() == []
    changed = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "due_date", "value": "2026-03-01"}])
    body = changed.json()
    assert body["review_status"] == "PENDING"  # edits after approval need a new approval
    assert any(i["rule_code"] == "DUE_BEFORE_INVOICE_DATE" for i in body["issues"])
    cleared = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "due_date", "value": None}])
    assert field(cleared.json(), "due_date")["value"] is None and cleared.json()["validation_status"] == "VALID"


def test_line_item_edit_add_delete(client):
    inv_id = process(client)["invoice_id"]
    r = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "line_items[1].line_total", "value": "250"}])
    body = r.json()
    assert body["validation_status"] == "INVALID"
    assert {i["rule_code"] for i in body["line_items"][1]["issues"]} == {"LINE_TOTAL_MISMATCH"}
    r = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "line_items[1]", "value": None}])
    body = r.json()
    assert [li["position"] for li in body["line_items"]] == [0] and body["next_line_position"] == 2
    assert any(i["rule_code"] == "SUBTOTAL_MISMATCH" for i in body["issues"])
    added = client.patch(f"/api/invoices/{inv_id}/fields", json=[
        {"field_path": "line_items[2].description", "value": "Software licence"},
        {"field_path": "line_items[2].quantity", "value": "2"},
        {"field_path": "line_items[2].unit_price", "value": "100"},
        {"field_path": "line_items[2].line_total", "value": "200"}]).json()
    assert [li["position"] for li in added["line_items"]] == [0, 2] and added["validation_status"] == "VALID"
    gone = client.patch(f"/api/invoices/{inv_id}/fields", json=[{"field_path": "line_items[1].quantity", "value": "1"}])
    assert gone.status_code == 404


def test_verify_clears_unsupported_warning(client):
    from app.db.models import FieldEvidence, Invoice
    from app.validation.service import revalidate

    inv_id = process(client)["invoice_id"]
    with SessionLocal() as db:  # simulate a value the extractor could not back with document text
        f = db.scalars(select(ExtractedField).where(ExtractedField.field_path == "buyer_name")).one()
        db.query(FieldEvidence).filter_by(extracted_field_id=f.id).update({"match_type": "not_found"})
        assert revalidate(db, db.get(Invoice, inv_id)) == "NEEDS_REVIEW"
        db.commit()
    detail = client.get(f"/api/invoices/{inv_id}").json()
    assert [i["rule_code"] for i in field(detail, "buyer_name")["issues"]] == ["UNSUPPORTED_VALUE"]
    verified = client.post(f"/api/invoices/{inv_id}/fields/verify",
                           json={"field_paths": ["buyer_name"], "verified": True}).json()
    assert verified["validation_status"] == "VALID" and field(verified, "buyer_name")["verified"] is True
    assert [c["action"] for c in client.get(f"/api/invoices/{inv_id}/corrections").json()] == ["verify"]
    item = client.post(f"/api/invoices/{inv_id}/fields/verify", json={"field_paths": ["line_items[0]"]}).json()
    assert item["line_items"][0]["verified"] is True

def test_csv_export_filters_line_items_and_formula_safety(client):
    a = process(client, name="a.pdf")["invoice_id"]
    process(client, name="b.pdf", total="1,180.00", extra=("note",))
    client.patch(f"/api/invoices/{a}/fields", json=[{"field_path": "supplier_name", "value": "=HYPERLINK(\"x\")"}])
    client.post(f"/api/invoices/{a}/approve", json={})
    rows = list(csv.DictReader(io.StringIO(client.get("/api/export/invoices.csv").text)))
    assert len(rows) == 2
    approved = list(csv.DictReader(io.StringIO(client.get("/api/export/invoices.csv?status=approved").text)))
    assert [r["invoice_id"] for r in approved] == [a]
    assert approved[0]["supplier_name"].startswith("'=")  # neutralised formula
    lines = list(csv.DictReader(io.StringIO(client.get("/api/export/invoices.csv?status=approved&include=line_items").text)))
    assert [(r["line_description"], r["line_total"]) for r in lines] == [("Consulting hours", "800"), ("Software licence", "200")]
    assert client.get("/api/export/invoices.csv?status=bogus").status_code == 422


def test_unknown_invoice_404(client):
    assert client.get("/api/invoices/nope").status_code == 404
    assert client.get("/api/export/invoices/nope.json").status_code == 404
