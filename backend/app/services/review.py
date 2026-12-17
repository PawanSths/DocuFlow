"""Human review actions. Every change is written to correction_history and triggers re-validation.
The model's original extracted_fields rows are never modified; edits add new rows with source=human."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.db.base import utcnow
from app.db.models import CorrectionHistory, ExtractedField, Invoice, InvoiceLineItem, ValidationIssue
from app.extraction.normalize import to_text
from app.extraction.schemas import get_spec
from app.services.extraction_store import normalize_value
from app.validation.service import current_fields, revalidate

PATH = re.compile(r"^(?:(?P<field>[a-z_]+)|line_items\[(?P<pos>\d+)\](?:\.(?P<item_field>[a-z_]+))?)$")


def parse_path(path: str, spec) -> tuple[str | None, int | None]:
    """Returns (field name, line item position). A bare 'line_items[3]' gives (None, 3)."""
    m = PATH.match(path or "")
    module = spec.module
    if m and m["field"] and m["field"] in module.FIELD_ORDER:
        return m["field"], None
    if m and m["pos"] is not None and (m["item_field"] is None or m["item_field"] in module.LINE_ITEM_FIELDS):
        return m["item_field"], int(m["pos"])
    raise ApiError(422, "INVALID_FIELD_PATH", f"Unknown field path '{path}'", {"field_path": path})


def _item(invoice: Invoice, pos: int) -> InvoiceLineItem | None:
    return next((li for li in invoice.line_items if li.position == pos), None)


def next_position(db: Session, invoice: Invoice) -> int:
    """Positions are never reused, so a new row can't inherit a deleted row's evidence or history."""
    used = {li.position for li in invoice.line_items}
    for path in db.scalars(select(ExtractedField.field_path).where(
            ExtractedField.extraction_run_id == invoice.extraction_run_id,
            ExtractedField.field_path.like("line_items[%"))):
        used.add(int(path[len("line_items["):path.index("]")]))
    return max(used, default=-1) + 1


def _back_to_pending(invoice: Invoice) -> None:
    invoice.review_status, invoice.reviewed_at, invoice.reject_reason = "PENDING", None, None


def apply_edits(db: Session, invoice: Invoice, edits: list[dict]) -> None:
    spec = get_spec(invoice.document.doc_type)
    dayfirst = get_settings().date_dayfirst
    fields = current_fields(db, invoice.extraction_run_id)
    changed = False
    for edit in edits:
        path, value = edit["field_path"], edit.get("value")
        name, pos = parse_path(path, spec)
        if name is None:  # whole line item: only deletion is supported
            item = _item(invoice, pos)
            if value is not None or item is None:
                raise ApiError(422, "INVALID_EDIT", "Use value null to delete an existing line item", {"field_path": path})
            invoice.line_items.remove(item)
            db.add(CorrectionHistory(invoice_id=invoice.id, field_path=path, previous_value=item.description,
                                     new_value=None, previous_source=None, action="delete"))
            changed = True
            continue
        vtype = spec.module.value_type(path)
        text = None if value is None or str(value).strip() == "" else str(value).strip()
        normalized = normalize_value(name, vtype, text, dayfirst) if text is not None else None
        if text is not None and normalized is None:
            raise ApiError(422, "INVALID_VALUE", f"'{text}' is not a valid {vtype} for {path}", {"field_path": path})
        if pos is None:
            target = invoice
        else:
            target = _item(invoice, pos)
            if target is None:
                if pos < next_position(db, invoice):
                    raise ApiError(404, "NOT_FOUND", "Line item was deleted", {"field_path": path})
                target = InvoiceLineItem(position=pos)
                invoice.line_items.append(target)
        previous = getattr(target, name)
        if to_text(previous) == to_text(normalized):
            continue  # no real change: not a correction
        setattr(target, name, normalized)
        prev_field = fields.get(path)
        new_field = ExtractedField(extraction_run_id=invoice.extraction_run_id, field_path=path, raw_value=text,
                                   normalized_value=to_text(normalized), value_type=vtype, source="human",
                                   verified=True, confidence=None)
        db.add(new_field)
        fields[path] = new_field
        db.add(CorrectionHistory(
            extracted_field_id=prev_field.id if prev_field else None, invoice_id=invoice.id, field_path=path,
            previous_value=to_text(previous), new_value=to_text(normalized),
            previous_source=prev_field.source if prev_field else None, action="edit",
        ))
        changed = True
    if changed:
        _back_to_pending(invoice)
        db.flush()
        revalidate(db, invoice)
    db.commit()


def set_verified(db: Session, invoice: Invoice, paths: list[str], verified: bool) -> None:
    spec = get_spec(invoice.document.doc_type)
    fields = current_fields(db, invoice.extraction_run_id)
    for path in paths:
        name, pos = parse_path(path, spec)
        if name is None:
            item = _item(invoice, pos)
            if item is None:
                raise ApiError(404, "NOT_FOUND", "Line item not found", {"field_path": path})
            item.verified = verified
            current = item.description
        else:
            field = fields.get(path)
            if field is None:
                raise ApiError(404, "NOT_FOUND", "Field not found", {"field_path": path})
            field.verified = verified
            current = field.normalized_value
        db.add(CorrectionHistory(extracted_field_id=None if name is None else fields[path].id, invoice_id=invoice.id,
                                 field_path=path, previous_value=current, new_value=current,
                                 previous_source=None if name is None else fields[path].source,
                                 action="verify" if verified else "unverify"))
    db.flush()
    revalidate(db, invoice)
    db.commit()


def open_errors(db: Session, invoice: Invoice) -> list[ValidationIssue]:
    return db.scalars(select(ValidationIssue).where(
        ValidationIssue.extraction_run_id == invoice.extraction_run_id, ValidationIssue.resolved.is_(False),
        ValidationIssue.severity == "ERROR")).all()


def approve(db: Session, invoice: Invoice, force: bool) -> None:
    errors = open_errors(db, invoice)
    if errors and not force:
        raise ApiError(409, "UNRESOLVED_ERRORS", f"{len(errors)} validation error(s) must be fixed first, or approve with force",
                       [{"field_path": e.field_path, "rule_code": e.rule_code, "message": e.message} for e in errors])
    invoice.review_status, invoice.reviewed_at, invoice.reject_reason = "APPROVED", utcnow(), None
    db.commit()


def reject(db: Session, invoice: Invoice, reason: str) -> None:
    invoice.review_status, invoice.reviewed_at, invoice.reject_reason = "REJECTED", utcnow(), reason
    db.commit()
