"""JSON and CSV exports of current (human-corrected) invoice values."""
import csv
import io
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.invoices import get_invoice_or_404, invoice_detail
from app.db.models import Document, Invoice
from app.db.session import get_db
from app.extraction.normalize import to_text
from app.extraction.schemas import get_spec

router = APIRouter(prefix="/api/export", tags=["export"])
LINE_COLUMNS = ["line_position", "line_description", "line_quantity", "line_unit_price", "line_tax_amount", "line_total"]


def export_dict(db: Session, invoice: Invoice) -> dict:
    detail = invoice_detail(db, invoice)
    return {
        "invoice_id": invoice.id, "document_id": invoice.document_id,
        "original_filename": detail["original_filename"],
        "validation_status": invoice.validation_status, "review_status": invoice.review_status,
        "reviewed_at": invoice.reviewed_at.isoformat() if invoice.reviewed_at else None,
        "reject_reason": invoice.reject_reason,
        "extraction": {"run_id": invoice.extraction_run_id, "provider": detail["provider"], "model": detail["model_name"]},
        "fields": {f["path"]: f["value"] for f in detail["fields"]},
        "line_items": [{"position": li["position"], **{k: v["value"] for k, v in li["fields"].items()}}
                       for li in detail["line_items"]],
        "evidence": {f["path"]: f["evidence"] for f in detail["fields"] if f["evidence"]},
        "open_issues": [{k: i[k] for k in ("field_path", "rule_code", "severity", "message")} for i in detail["issues"]],
    }


def _safe(value) -> str:
    """Stops spreadsheet formula injection: cells starting with = + - @ are prefixed with a quote."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/invoices/{invoice_id}.json")
def export_invoice_json(invoice_id: str, db: Session = Depends(get_db)):
    invoice = get_invoice_or_404(db, invoice_id)
    body = json.dumps(export_dict(db, invoice), indent=2, ensure_ascii=False, default=str)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="invoice-{invoice_id}.json"'})


@router.get("/invoices.csv")
def export_invoices_csv(status: str = Query("all", pattern="^(all|approved|rejected|pending)$"),
                        include: str | None = Query(None, pattern="^line_items$"), db: Session = Depends(get_db)):
    stmt = select(Invoice).join(Document).options(selectinload(Invoice.line_items), selectinload(Invoice.document))
    if status != "all":
        stmt = stmt.where(Invoice.review_status == status.upper())
    invoices = db.scalars(stmt.order_by(Document.uploaded_at)).all()
    fields = get_spec("invoice").module.FIELD_ORDER
    header = ["invoice_id", "document_id", "original_filename", *fields, "validation_status", "review_status",
              "reviewed_at"]
    if include:
        header += LINE_COLUMNS
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for inv in invoices:
        if inv.document.doc_type != "invoice":
            raise ApiError(500, "UNSUPPORTED_TYPE", "CSV export supports invoices only")
        base = [inv.id, inv.document_id, inv.document.original_filename,
                *[to_text(getattr(inv, f)) for f in fields], inv.validation_status, inv.review_status,
                inv.reviewed_at.isoformat() if inv.reviewed_at else None]
        if not include:
            writer.writerow([_safe(v) for v in base])
            continue
        for li in inv.line_items or [None]:
            line = [None] * len(LINE_COLUMNS) if li is None else [
                li.position, li.description, to_text(li.quantity), to_text(li.unit_price), to_text(li.tax_amount),
                to_text(li.line_total)]
            writer.writerow([_safe(v) for v in base + line])
    name = f"invoices-{status}{'-line-items' if include else ''}.csv"
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
