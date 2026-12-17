"""Turns validated model output into per-field records ({value, evidence, page, source, confidence})
and saves them. extracted_fields keeps the model's original answer forever; invoices holds current values."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import ExtractedField, ExtractionRun, FieldEvidence, Invoice, InvoiceLineItem
from app.extraction.evidence import EvidenceMatch, locate
from app.extraction.normalize import (normalize_amount, normalize_currency, normalize_date, normalize_text,
                                      to_text)
from app.extraction.schemas import DocTypeSpec
from app.processing.ir import DocumentIR


@dataclass
class FieldRecord:
    path: str
    raw: object
    value: object  # normalized: str | Decimal | date | None
    value_type: str
    evidence: str | None
    match: EvidenceMatch

    @property
    def invalid(self) -> bool:
        """Model gave something, but it could not be read as a number/date."""
        return self.raw not in (None, "") and self.value is None


def normalize_value(field: str, value_type: str, raw, dayfirst: bool):
    if value_type == "decimal":
        amount = normalize_amount(raw)
        # A discount printed as "-97.53" is a discount of 97.53; the total rule subtracts it.
        return abs(amount) if field == "discount" and amount is not None else amount
    if value_type == "date":
        return normalize_date(raw, dayfirst)
    if field == "currency":
        return normalize_currency(raw)
    return normalize_text(raw)


def build_records(data: dict, spec: DocTypeSpec, ir: DocumentIR, dayfirst: bool) -> list[FieldRecord]:
    module = spec.module
    records = []
    for field in module.FIELD_ORDER:
        raw, evidence = data.get(field), normalize_text(data.get(f"{field}_evidence"))
        vtype = module.value_type(field)
        value = normalize_value(field, vtype, raw, dayfirst)
        quote = evidence or (normalize_text(raw) if raw is not None else None)
        match = locate(quote, ir) if raw not in (None, "") else EvidenceMatch("not_found")
        records.append(FieldRecord(field, raw, value, vtype, evidence, match))
    for i, item in enumerate(data.get("line_items", [])):
        evidence = normalize_text(item.get("evidence"))
        match = locate(evidence or normalize_text(item.get("description")), ir)
        for name in module.LINE_ITEM_FIELDS:
            path = f"line_items[{i}].{name}"
            vtype = module.value_type(path)
            raw = item.get(name)
            records.append(FieldRecord(path, raw, normalize_value(name, vtype, raw, dayfirst), vtype, evidence, match))
    return records


def _apply_to_invoice(invoice: Invoice, records: list[FieldRecord], spec: DocTypeSpec) -> None:
    top = {r.path: r.value for r in records if not r.path.startswith("line_items[")}
    for field in spec.module.FIELD_ORDER:
        setattr(invoice, field, top.get(field))
    invoice.line_items.clear()
    items: dict[int, dict] = {}
    for r in records:
        if r.path.startswith("line_items["):
            idx = int(r.path[len("line_items["):r.path.index("]")])
            items.setdefault(idx, {})[r.path.split(".")[-1]] = r.value
    for idx in sorted(items):
        invoice.line_items.append(InvoiceLineItem(position=idx, **items[idx]))


def save_extraction(db: Session, run: ExtractionRun, spec: DocTypeSpec, data: dict, ir: DocumentIR,
                    dayfirst: bool) -> Invoice:
    records = build_records(data, spec, ir, dayfirst)
    for r in records:
        m = r.match
        field = ExtractedField(
            extraction_run_id=run.id, field_path=r.path,
            raw_value=None if r.raw is None else str(r.raw), normalized_value=to_text(r.value),
            value_type=r.value_type, source="rule_based" if run.provider == "fixture" else "model_extraction",
            confidence=m.confidence,  # OCR line score only; model confidence is never trusted
        )
        bbox = m.bbox or (None, None, None, None)
        field.evidence.append(FieldEvidence(
            page_number=m.page_number, evidence_text=r.evidence, bbox_x0=bbox[0], bbox_y0=bbox[1],
            bbox_x1=bbox[2], bbox_y1=bbox[3], match_type=m.match_type, match_score=m.score,
        ))
        db.add(field)

    invoice = run.document.invoice
    if invoice is None:
        invoice = Invoice(document_id=run.document_id)
        db.add(invoice)
    invoice.extraction_run_id = run.id
    invoice.review_status, invoice.reviewed_at, invoice.reject_reason = "PENDING", None, None
    invoice.validation_status = None
    _apply_to_invoice(invoice, records, spec)
    return invoice
