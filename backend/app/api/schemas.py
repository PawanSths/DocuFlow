"""Response shapes sent to the frontend."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    page_count: int | None
    doc_type: str
    status: str
    error_message: str | None
    uploaded_at: datetime
    updated_at: datetime
    latest_run_id: str | None = None
    invoice_id: str | None = None
    supplier_name: str | None = None
    invoice_number: str | None = None
    total_amount: Decimal | None = None
    currency: str | None = None
    validation_status: str | None = None
    review_status: str | None = None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    page_size: int


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    status: str
    error_message: str | None
    parse_method: str | None
    ocr_engine: str | None
    provider: str | None
    model_name: str | None
    prompt_version: str | None
    parse_seconds: float | None
    extract_seconds: float | None
    prompt_tokens: int | None
    completion_tokens: int | None
    started_at: datetime
    finished_at: datetime | None
    page_count: int | None = None


class RunText(BaseModel):
    run_id: str
    method: str | None
    full_text: str
    pages: list[dict]
    errors: list[str]


class DashboardStats(BaseModel):
    total_documents: int
    processed: int
    pending_review: int
    failed: int
    average_processing_seconds: float | None
    field_accuracy: float | None
    field_accuracy_source: str | None
    recent_documents: list[DocumentOut]
