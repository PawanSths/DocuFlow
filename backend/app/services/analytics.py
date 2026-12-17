"""Numbers for the Analytics page and the benchmark report. Everything comes from the database
or from benchmark report files; nothing is estimated."""
import json
import re
from pathlib import Path

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import CorrectionHistory, ExtractedField, ExtractionRun, Invoice


def human_correction_rate(db: Session) -> dict:
    """Edited fields ÷ extracted fields, over invoices' current extraction runs."""
    current_runs = select(Invoice.extraction_run_id).where(Invoice.extraction_run_id.is_not(None))
    extracted = db.scalar(select(func.count(ExtractedField.id)).where(
        ExtractedField.source != "human", ExtractedField.extraction_run_id.in_(current_runs))) or 0
    edited = db.scalar(select(func.count()).select_from(
        select(CorrectionHistory.invoice_id, CorrectionHistory.field_path)
        .where(CorrectionHistory.action == "edit").distinct().subquery())) or 0
    reviewed = db.scalar(select(func.count(Invoice.id)).where(Invoice.review_status != "PENDING")) or 0
    return {"edited_fields": edited, "extracted_fields": extracted, "reviewed_invoices": reviewed,
            "rate": round(edited / extracted, 4) if extracted and (edited or reviewed) else None}


def most_corrected_fields(db: Session, limit: int = 10) -> list[dict]:
    rows = db.execute(select(CorrectionHistory.field_path, func.count()).where(CorrectionHistory.action == "edit")
                      .group_by(CorrectionHistory.field_path)).all()
    counts: dict[str, int] = {}
    for path, n in rows:  # line_items[3].quantity -> line_items[].quantity
        key = re.sub(r"\[\d+\]", "[]", path)
        counts[key] = counts.get(key, 0) + n
    return [{"field_path": k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:limit]]


def provider_stats(db: Session) -> list[dict]:
    rows = db.execute(
        select(ExtractionRun.provider, ExtractionRun.model_name, func.count(ExtractionRun.id),
               func.sum(case((ExtractionRun.status == "EXTRACTION_FAILED", 1), else_=0)),
               func.avg(ExtractionRun.extract_seconds))
        .where(ExtractionRun.provider.is_not(None)).group_by(ExtractionRun.provider, ExtractionRun.model_name)
    ).all()
    return [{"provider": p, "model": m, "runs": n, "failed": int(f or 0),
             "avg_extract_seconds": round(a, 2) if a is not None else None} for p, m, n, f, a in rows]


def load_reports(reports_dir: Path) -> list[dict]:
    reports = []
    for path in sorted(reports_dir.glob("benchmark-*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and "meta" in data and "metrics" in data:
            data["meta"]["file"] = path.name
            reports.append(data)
    return sorted(reports, key=lambda r: r["meta"].get("generated_at", ""))


def latest_reports_by_provider(reports_dir: Path) -> list[dict]:
    latest: dict[str, dict] = {}
    for r in load_reports(reports_dir):
        latest[r["meta"]["provider"]] = r
    return list(latest.values())


def report_summary(r: dict) -> dict:
    m, meta = r["metrics"], r["meta"]
    return {
        "provider": meta["provider"], "model": meta.get("model"), "generated_at": meta["generated_at"],
        "documents": m["documents"], "file": meta.get("file"),
        "field_accuracy": m["field_exact_match"]["accuracy"], "date_accuracy": m["date_accuracy"]["accuracy"],
        "numeric_accuracy": m["numeric_accuracy"]["accuracy"], "line_item_f1": m["line_items"]["f1"],
        "schema_valid_rate": m["schema_validity"]["valid_rate"],
        "missing_field_detection": m["missing_field_detection"]["accuracy"],
        "unsupported_value_rate": m["unsupported_value_rate"]["rate"],
        "avg_seconds": m["timing_seconds"]["total"]["avg"], "p95_seconds": m["timing_seconds"]["total"]["p95"],
        "per_field": {f: v["accuracy"] for f, v in m["per_field"].items()},
        "groups": {k: v["accuracy"] for k, v in m["groups"].items()},
    }
