"""All database tables. Files live on disk; the DB only stores their paths."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTCDateTime, new_id, utcnow

Money = Numeric(18, 4)


def _id() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def _fk(target: str, nullable: bool = False, ondelete: str = "CASCADE") -> Mapped:
    return mapped_column(String(36), ForeignKey(target, ondelete=ondelete), index=True, nullable=nullable)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = _id()
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(512))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    page_count: Mapped[int | None] = mapped_column(Integer)
    doc_type: Mapped[str] = mapped_column(String(32), default="invoice")
    status: Mapped[str] = mapped_column(String(32), default="UPLOADED", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    runs: Mapped[list["ExtractionRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True,
        order_by="ExtractionRun.started_at",
    )
    invoice: Mapped["Invoice | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True, uselist=False,
    )


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"

    id: Mapped[str] = _id()
    document_id: Mapped[str] = _fk("documents.id")
    parse_method: Mapped[str | None] = mapped_column(String(20))
    ocr_engine: Mapped[str | None] = mapped_column(String(50))
    provider: Mapped[str | None] = mapped_column(String(30))
    model_name: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(32), default="UPLOADED", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    document_ir: Mapped[dict | None] = mapped_column(JSON)
    raw_model_output: Mapped[str | None] = mapped_column(Text)
    parse_seconds: Mapped[float | None] = mapped_column(Float)
    extract_seconds: Mapped[float | None] = mapped_column(Float)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    document: Mapped[Document] = relationship(back_populates="runs")
    fields: Mapped[list["ExtractedField"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True,
    )
    issues: Mapped[list["ValidationIssue"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True,
    )


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = _id()
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True
    )
    extraction_run_id: Mapped[str | None] = _fk("extraction_runs.id", nullable=True, ondelete="SET NULL")

    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(10))
    purchase_order_number: Mapped[str | None] = mapped_column(String(100))
    supplier_name: Mapped[str | None] = mapped_column(String(255))
    supplier_address: Mapped[str | None] = mapped_column(Text)
    supplier_tax_id: Mapped[str | None] = mapped_column(String(100))
    supplier_email: Mapped[str | None] = mapped_column(String(255))
    supplier_phone: Mapped[str | None] = mapped_column(String(100))
    buyer_name: Mapped[str | None] = mapped_column(String(255))
    buyer_address: Mapped[str | None] = mapped_column(Text)
    buyer_tax_id: Mapped[str | None] = mapped_column(String(100))
    subtotal: Mapped[Decimal | None] = mapped_column(Money)
    discount: Mapped[Decimal | None] = mapped_column(Money)
    tax_rate: Mapped[Decimal | None] = mapped_column(Money)  # percent, e.g. 18 = 18%
    tax_amount: Mapped[Decimal | None] = mapped_column(Money)
    other_charges: Mapped[Decimal | None] = mapped_column(Money)
    total_amount: Mapped[Decimal | None] = mapped_column(Money)
    amount_due: Mapped[Decimal | None] = mapped_column(Money)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    bank_details: Mapped[str | None] = mapped_column(Text)

    validation_status: Mapped[str | None] = mapped_column(String(20), index=True)
    review_status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    reject_reason: Mapped[str | None] = mapped_column(Text)

    document: Mapped[Document] = relationship(back_populates="invoice")
    line_items: Mapped[list["InvoiceLineItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", passive_deletes=True,
        order_by="InvoiceLineItem.position",
    )


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id: Mapped[str] = _id()
    invoice_id: Mapped[str] = _fk("invoices.id")
    position: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Money)
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    tax_amount: Mapped[Decimal | None] = mapped_column(Money)
    line_total: Mapped[Decimal | None] = mapped_column(Money)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    invoice: Mapped[Invoice] = relationship(back_populates="line_items")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[str] = _id()
    extraction_run_id: Mapped[str] = _fk("extraction_runs.id")
    field_path: Mapped[str] = mapped_column(String(100), index=True)
    raw_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    value_type: Mapped[str] = mapped_column(String(20))  # string | date | decimal
    source: Mapped[str] = mapped_column(String(30))  # model_extraction | rule_based | human
    confidence: Mapped[float | None] = mapped_column(Float)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    run: Mapped[ExtractionRun] = relationship(back_populates="fields")
    evidence: Mapped[list["FieldEvidence"]] = relationship(
        back_populates="field", cascade="all, delete-orphan", passive_deletes=True,
    )


class FieldEvidence(Base):
    __tablename__ = "field_evidence"

    id: Mapped[str] = _id()
    extracted_field_id: Mapped[str] = _fk("extracted_fields.id")
    page_number: Mapped[int | None] = mapped_column(Integer)
    evidence_text: Mapped[str | None] = mapped_column(Text)
    bbox_x0: Mapped[float | None] = mapped_column(Float)
    bbox_y0: Mapped[float | None] = mapped_column(Float)
    bbox_x1: Mapped[float | None] = mapped_column(Float)
    bbox_y1: Mapped[float | None] = mapped_column(Float)
    match_type: Mapped[str] = mapped_column(String(20))  # exact | fuzzy | not_found
    match_score: Mapped[float | None] = mapped_column(Float)

    field: Mapped[ExtractedField] = relationship(back_populates="evidence")


class ValidationIssue(Base):
    __tablename__ = "validation_issues"

    id: Mapped[str] = _id()
    extraction_run_id: Mapped[str] = _fk("extraction_runs.id")
    field_path: Mapped[str | None] = mapped_column(String(100))
    rule_code: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(10))  # ERROR | WARNING
    message: Mapped[str] = mapped_column(Text)
    expected_value: Mapped[str | None] = mapped_column(Text)
    actual_value: Mapped[str | None] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)

    run: Mapped[ExtractionRun] = relationship(back_populates="issues")


class CorrectionHistory(Base):
    __tablename__ = "correction_history"

    id: Mapped[str] = _id()
    extracted_field_id: Mapped[str | None] = _fk("extracted_fields.id", nullable=True, ondelete="SET NULL")
    invoice_id: Mapped[str] = _fk("invoices.id")
    field_path: Mapped[str] = mapped_column(String(100), index=True)
    previous_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    previous_source: Mapped[str | None] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(20))  # edit | verify | unverify
    corrected_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
