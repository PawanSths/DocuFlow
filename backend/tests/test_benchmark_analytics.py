"""Benchmark metrics (pure functions) and the analytics/dashboard endpoints."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))

from metrics import evaluate, field_correct, match_line_items  # noqa: E402
from tests.conftest import make_invoice_pdf  # noqa: E402


def test_field_comparison_rules():
    assert field_correct("total_amount", "1180", "1180.00") and field_correct("total_amount", "1180.004", "1180.00")
    assert not field_correct("total_amount", "1180.02", "1180.00")
    assert field_correct("invoice_date", "2026-03-12", "2026-03-12") and not field_correct("invoice_date", "2026-12-03", "2026-03-12")
    assert field_correct("supplier_address", "221B Baker Street London", "221B Baker Street, London")
    assert field_correct("bank_details", "GB29 NWBK 6016", "IBAN: GB29 NWBK 6016")
    assert field_correct("due_date", None, None) and not field_correct("due_date", "2026-01-01", None)
    assert not field_correct("supplier_name", None, "Globex")


def test_line_item_matching_is_one_to_one():
    gt = [{"description": "Widget A", "quantity": "2.00", "unit_price": "10.00", "line_total": "20.00"},
          {"description": "Widget A", "quantity": "1.00", "unit_price": "10.00", "line_total": "10.00"}]
    pred = [{"description": "widget a", "quantity": "2", "unit_price": "10", "line_total": "20"},
            {"description": "Widget A", "quantity": "2", "unit_price": "10", "line_total": "20"}]
    assert match_line_items(pred, gt) == 1  # the second prediction does not match the 1-unit row


def doc(fields, truth_fields, ok=True, items=(), gt_items=(), attempts=1, evidence=None, scanned=False):
    return {"truth": {"id": "x", "layout": "classic", "scanned": scanned, "fields": truth_fields, "line_items": list(gt_items)},
            "ok": ok, "status": "VALIDATED" if ok else "EXTRACTION_FAILED", "fields": fields, "items": list(items),
            "evidence": evidence or {}, "attempts": attempts, "timings": {"parse": 1.0, "extract": 2.0, "total": 3.0},
            "tokens": {"prompt": None, "completion": None}}


def test_evaluate_counts_failures_hallucinations_and_retries():
    gt = {"invoice_number": "A1", "total_amount": "10.00", "due_date": None}
    m = evaluate([
        doc({"invoice_number": "A1", "total_amount": "10", "due_date": "2026-01-01"}, gt, attempts=2,
            evidence={"due_date": "not_found"}),
        doc({}, gt, ok=False),
    ])
    assert m["field_exact_match"] == {"correct": 2, "total": 4, "accuracy": 0.5}  # failed doc counts as wrong
    # 20 absent fields in the successful doc (22 minus 2 present); due_date was invented, the other 19 left null
    assert m["missing_field_detection"] == {"correct": 19, "total": 20, "accuracy": 0.95}
    assert m["unsupported_value_rate"]["count"] == 1
    assert m["schema_validity"]["after_retry"] == 1 and m["schema_validity"]["failed"] == 1
    assert m["timing_seconds"]["total"] == {"avg": 3.0, "p95": 3.0}


def write_report(provider: str, accuracy: float, when: str):
    reports = Path(os.environ["BENCHMARK_REPORTS_DIR"])
    reports.mkdir(parents=True, exist_ok=True)
    m = evaluate([doc({"invoice_number": "A1"}, {"invoice_number": "A1"})])
    m["field_exact_match"]["accuracy"] = accuracy
    report = {"meta": {"provider": provider, "model": "m", "generated_at": when}, "metrics": m}
    (reports / f"benchmark-{provider}-{when[:10]}.json").write_text(json.dumps(report), encoding="utf-8")
    return reports


def test_dashboard_and_analytics_use_real_reports_and_db(client):
    empty = client.get("/api/stats/analytics").json()
    assert empty["benchmarks"] == [] and empty["human_correction_rate"]["rate"] is None
    assert client.get("/api/stats/dashboard").json()["field_accuracy"] is None

    reports = write_report("ollama", 0.81, "2026-11-14T10:00:00+00:00")
    write_report("fixture", 0.93, "2026-11-15T10:00:00+00:00")
    try:
        dash = client.get("/api/stats/dashboard").json()
        assert dash["field_accuracy"] == 0.93 and dash["field_accuracy_source"].startswith("fixture benchmark")

        r = client.post("/api/documents", files={"file": ("a.pdf", make_invoice_pdf(total="1,280.00"), "application/pdf")})
        inv = client.get(f"/api/documents/{r.json()['id']}").json()["invoice_id"]
        client.patch(f"/api/invoices/{inv}/fields", json=[{"field_path": "total_amount", "value": "1180"},
                                                         {"field_path": "line_items[0].quantity", "value": "9"}])
        a = client.get("/api/stats/analytics").json()
        assert [b["provider"] for b in a["benchmarks"]] == ["fixture", "ollama"]
        assert a["totals"]["processed"] == 1 and a["timing"]["avg_extract_seconds"] is not None
        hcr = a["human_correction_rate"]
        assert hcr["edited_fields"] == 2 and hcr["extracted_fields"] == 32 and hcr["rate"] == round(2 / 32, 4)
        assert {f["field_path"] for f in a["most_corrected_fields"]} == {"total_amount", "line_items[].quantity"}
        assert a["providers"][0]["provider"] == "fixture" and a["providers"][0]["runs"] == 1
    finally:
        for p in reports.glob("*.json"):
            p.unlink()
