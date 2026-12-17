"""Runs all rules against an invoice's CURRENT values and keeps validation_issues in sync:
issues that no longer apply are marked resolved (kept as history), new ones are added."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ExtractedField, Invoice, ValidationIssue
from app.extraction.schemas import get_spec
from app.validation import rules


def current_fields(db: Session, run_id: str) -> dict[str, ExtractedField]:
    """Latest row per field path: the model's row, or a later human correction row."""
    rows = db.scalars(select(ExtractedField).where(ExtractedField.extraction_run_id == run_id)
                      .order_by(ExtractedField.created_at)).all()
    latest: dict[str, ExtractedField] = {}
    for row in rows:
        latest[row.field_path] = row
    return latest


def _state(f: ExtractedField) -> rules.FieldState:
    ev = f.evidence[0] if f.evidence else None
    return rules.FieldState(path=f.field_path, raw=f.raw_value, value=f.normalized_value, value_type=f.value_type,
                            source=f.source, verified=f.verified, match_type=ev.match_type if ev else None,
                            confidence=f.confidence)


def compute_issues(db: Session, invoice: Invoice) -> list[dict]:
    settings = get_settings()
    tol = settings.amount_tolerance
    spec = get_spec(invoice.document.doc_type)
    items = [dict(position=li.position, quantity=li.quantity, unit_price=li.unit_price, tax_amount=li.tax_amount,
                  line_total=li.line_total) for li in invoice.line_items]
    values = {f: getattr(invoice, f) for f in spec.module.DECIMAL_FIELDS}
    states = [_state(f) for f in current_fields(db, invoice.extraction_run_id).values()]
    return [
        *rules.field_issues(states, {li.position for li in invoice.line_items},
                            {li.position for li in invoice.line_items if li.verified}, settings.low_ocr_confidence),
        *rules.date_issues(invoice.invoice_date, invoice.due_date),
        *rules.line_item_issues(items, tol),
        *rules.amount_issues(values, items, tol),
    ]


def revalidate(db: Session, invoice: Invoice) -> str:
    new = {(i["field_path"], i["rule_code"]): i for i in compute_issues(db, invoice)}
    existing = db.scalars(select(ValidationIssue).where(
        ValidationIssue.extraction_run_id == invoice.extraction_run_id, ValidationIssue.resolved.is_(False))).all()
    for old in existing:
        key = (old.field_path, old.rule_code)
        if key in new:
            fresh = new.pop(key)
            old.message, old.expected_value, old.actual_value = fresh["message"], fresh["expected_value"], fresh["actual_value"]
        else:
            old.resolved = True
    for fresh in new.values():
        db.add(ValidationIssue(extraction_run_id=invoice.extraction_run_id, **fresh))
    db.flush()
    open_issues = [dict(severity=i.severity, rule_code=i.rule_code) for i in db.scalars(select(ValidationIssue).where(
        ValidationIssue.extraction_run_id == invoice.extraction_run_id, ValidationIssue.resolved.is_(False)))]
    invoice.validation_status = rules.overall_status(open_issues)
    return invoice.validation_status
