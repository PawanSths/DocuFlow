"""Dashboard numbers, computed from the database only."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.documents import document_out
from app.api.schemas import DashboardStats
from app.config import get_settings
from app.db.models import Document, ExtractionRun, Invoice
from app.db.session import get_db
from app.services import analytics

router = APIRouter(prefix="/api/stats", tags=["stats"])

PROCESSED = ("EXTRACTED", "VALIDATED")
FAILED = ("PARSE_FAILED", "EXTRACTION_FAILED")


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    total = count(select(func.count(Document.id)))
    processed = count(select(func.count(Document.id)).where(Document.status.in_(PROCESSED)))
    failed = count(select(func.count(Document.id)).where(Document.status.in_(FAILED)))
    pending = count(select(func.count(Invoice.id)).where(Invoice.review_status == "PENDING"))
    avg = db.scalar(
        select(func.avg(func.coalesce(ExtractionRun.parse_seconds, 0) + func.coalesce(ExtractionRun.extract_seconds, 0)))
        .where(ExtractionRun.finished_at.is_not(None))
    )
    recent = db.scalars(
        select(Document).options(selectinload(Document.runs), selectinload(Document.invoice))
        .order_by(Document.uploaded_at.desc()).limit(5)
    ).all()
    report = _accuracy_report()
    return DashboardStats(
        total_documents=total, processed=processed, pending_review=pending, failed=failed,
        average_processing_seconds=round(avg, 2) if avg is not None else None,
        field_accuracy=report["field_accuracy"] if report else None,
        field_accuracy_source=(f"{report['provider']} benchmark · {report['documents']} synthetic docs · "
                               f"{report['generated_at'][:10]}") if report else None,
        recent_documents=[document_out(d) for d in recent],
    )


def _accuracy_report() -> dict | None:
    """Latest benchmark for the configured provider, else the latest of any provider."""
    settings = get_settings()
    reports = analytics.latest_reports_by_provider(settings.benchmark_reports_dir)
    if not reports:
        return None
    own = [r for r in reports if r["meta"]["provider"] == settings.llm_provider]
    chosen = own[0] if own else max(reports, key=lambda r: r["meta"]["generated_at"])
    return analytics.report_summary(chosen)


@router.get("/analytics")
def analytics_stats(db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    finished = ExtractionRun.finished_at.is_not(None)
    avg_parse = db.scalar(select(func.avg(ExtractionRun.parse_seconds)).where(finished))
    avg_extract = db.scalar(select(func.avg(ExtractionRun.extract_seconds)).where(finished))
    reports = analytics.latest_reports_by_provider(get_settings().benchmark_reports_dir)
    return {
        "totals": {
            "documents": count(select(func.count(Document.id))),
            "processed": count(select(func.count(Document.id)).where(Document.status.in_(PROCESSED))),
            "failed": count(select(func.count(Document.id)).where(Document.status.in_(FAILED))),
            "approved": count(select(func.count(Invoice.id)).where(Invoice.review_status == "APPROVED")),
            "rejected": count(select(func.count(Invoice.id)).where(Invoice.review_status == "REJECTED")),
        },
        "timing": {"avg_parse_seconds": round(avg_parse, 2) if avg_parse is not None else None,
                   "avg_extract_seconds": round(avg_extract, 2) if avg_extract is not None else None},
        "human_correction_rate": analytics.human_correction_rate(db),
        "most_corrected_fields": analytics.most_corrected_fields(db),
        "providers": analytics.provider_stats(db),
        "benchmarks": sorted((analytics.report_summary(r) for r in reports), key=lambda s: s["provider"]),
    }
