"""Review API: invoice with values, evidence and issues; edits, verification, approve/reject, corrections."""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import not_found
from app.db.models import CorrectionHistory, ExtractedField, Invoice, ValidationIssue
from app.db.session import get_db
from app.extraction.normalize import to_text
from app.extraction.schemas import get_spec
from app.services import review
from app.validation.service import current_fields

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


class FieldEdit(BaseModel):
    field_path: str
    value: str | int | float | None = None


class VerifyRequest(BaseModel):
    field_paths: list[str] = Field(min_length=1)
    verified: bool = True


class ApproveRequest(BaseModel):
    force: bool = False


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class CorrectionOut(BaseModel):
    id: str
    field_path: str
    previous_value: str | None
    new_value: str | None
    previous_source: str | None
    action: str
    corrected_at: datetime


def get_invoice_or_404(db: Session, invoice_id: str) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise not_found("Invoice", invoice_id)
    return invoice


def original_fields(db: Session, run_id: str) -> dict[str, ExtractedField]:
    """The extractor's own row per path (never a human row)."""
    rows = db.scalars(select(ExtractedField).where(ExtractedField.extraction_run_id == run_id,
                                                   ExtractedField.source != "human")).all()
    return {r.field_path: r for r in rows}


def open_issues(db: Session, run_id: str | None) -> list[ValidationIssue]:
    return db.scalars(select(ValidationIssue).where(ValidationIssue.extraction_run_id == run_id,
                                                    ValidationIssue.resolved.is_(False))).all()


def issue_out(i: ValidationIssue) -> dict:
    return {"id": i.id, "field_path": i.field_path, "rule_code": i.rule_code, "severity": i.severity,
            "message": i.message, "expected_value": i.expected_value, "actual_value": i.actual_value}


def _evidence(f: ExtractedField | None) -> dict | None:
    ev = f.evidence[0] if f and f.evidence else None
    if ev is None:
        return None
    bbox = [ev.bbox_x0, ev.bbox_y0, ev.bbox_x1, ev.bbox_y1] if ev.bbox_x0 is not None else None
    return {"text": ev.evidence_text, "page_number": ev.page_number, "bbox": bbox,
            "match_type": ev.match_type, "match_score": ev.match_score}


def invoice_detail(db: Session, invoice: Invoice) -> dict:
    spec = get_spec(invoice.document.doc_type)
    run = next((r for r in invoice.document.runs if r.id == invoice.extraction_run_id), None)
    current = current_fields(db, invoice.extraction_run_id) if run else {}
    originals = original_fields(db, invoice.extraction_run_id) if run else {}
    issues = [issue_out(i) for i in open_issues(db, invoice.extraction_run_id)]

    def field_out(path: str, value) -> dict:
        cur, orig = current.get(path), originals.get(path)
        return {
            "path": path, "value": to_text(value), "value_type": spec.module.value_type(path),
            "original_value": orig.normalized_value if orig else None, "raw_value": orig.raw_value if orig else None,
            "source": cur.source if cur else None, "verified": bool(cur and cur.verified),
            "confidence": orig.confidence if orig else None, "evidence": _evidence(orig),
            "issues": [i for i in issues if i["field_path"] == path],
        }

    line_items = []
    for li in invoice.line_items:
        prefix = f"line_items[{li.position}]"
        line_items.append({
            "position": li.position, "verified": li.verified,
            "evidence": _evidence(originals.get(f"{prefix}.description")),
            "fields": {name: field_out(f"{prefix}.{name}", getattr(li, name)) for name in spec.module.LINE_ITEM_FIELDS},
            "issues": [i for i in issues if (i["field_path"] or "").startswith(prefix)],
        })
    ir_pages = (run.document_ir or {}).get("pages", []) if run else []
    return {
        "id": invoice.id, "document_id": invoice.document_id, "original_filename": invoice.document.original_filename,
        "extraction_run_id": invoice.extraction_run_id, "provider": run.provider if run else None,
        "model_name": run.model_name if run else None, "parse_method": run.parse_method if run else None,
        "validation_status": invoice.validation_status, "review_status": invoice.review_status,
        "reviewed_at": invoice.reviewed_at, "reject_reason": invoice.reject_reason,
        "pages": [{"number": p["number"], "width": p["width"], "height": p["height"]} for p in ir_pages],
        "fields": [field_out(f, getattr(invoice, f)) for f in spec.module.FIELD_ORDER],
        "line_items": line_items,
        "next_line_position": review.next_position(db, invoice),
        "issues": issues,
    }


@router.get("/{invoice_id}")
def get_invoice(invoice_id: str, db: Session = Depends(get_db)):
    return invoice_detail(db, get_invoice_or_404(db, invoice_id))


@router.patch("/{invoice_id}/fields")
def edit_fields(invoice_id: str, edits: list[FieldEdit], db: Session = Depends(get_db)):
    invoice = get_invoice_or_404(db, invoice_id)
    review.apply_edits(db, invoice, [e.model_dump() for e in edits])
    return invoice_detail(db, invoice)


@router.post("/{invoice_id}/fields/verify")
def verify_fields(invoice_id: str, body: VerifyRequest, db: Session = Depends(get_db)):
    invoice = get_invoice_or_404(db, invoice_id)
    review.set_verified(db, invoice, body.field_paths, body.verified)
    return invoice_detail(db, invoice)


@router.post("/{invoice_id}/approve")
def approve_invoice(invoice_id: str, body: ApproveRequest | None = None, db: Session = Depends(get_db)):
    invoice = get_invoice_or_404(db, invoice_id)
    review.approve(db, invoice, force=bool(body and body.force))
    return invoice_detail(db, invoice)


@router.post("/{invoice_id}/reject")
def reject_invoice(invoice_id: str, body: RejectRequest, db: Session = Depends(get_db)):
    invoice = get_invoice_or_404(db, invoice_id)
    review.reject(db, invoice, body.reason.strip())
    return invoice_detail(db, invoice)


@router.get("/{invoice_id}/corrections", response_model=list[CorrectionOut])
def list_corrections(invoice_id: str, db: Session = Depends(get_db)):
    get_invoice_or_404(db, invoice_id)
    return db.scalars(select(CorrectionHistory).where(CorrectionHistory.invoice_id == invoice_id)
                      .order_by(CorrectionHistory.corrected_at.desc())).all()
