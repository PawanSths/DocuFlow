"""Document upload, listing, detail, file download and delete."""
from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError, not_found
from app.api.runs import run_out
from app.api.schemas import DocumentOut, DocumentPage, RunOut
from app.config import get_settings
from app.db.models import Document, Invoice
from app.db.session import get_db
from app.processing.parser import page_image_path
from app.services.jobs import submit_run
from app.services.pipeline import ACTIVE_STATUSES, start_run
from app.services.uploads import save_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])


def document_out(doc: Document) -> DocumentOut:
    out = DocumentOut.model_validate(doc)
    if doc.runs:
        out.latest_run_id = doc.runs[-1].id
    inv = doc.invoice
    if inv:
        out.invoice_id = inv.id
        out.supplier_name, out.invoice_number = inv.supplier_name, inv.invoice_number
        out.total_amount, out.currency = inv.total_amount, inv.currency
        out.validation_status, out.review_status = inv.validation_status, inv.review_status
    return out


def get_document_or_404(db: Session, document_id: str) -> Document:
    doc = db.get(Document, document_id)
    if not doc:
        raise not_found("Document", document_id)
    return doc


@router.post("", status_code=201, response_model=DocumentOut)
def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    doc = save_upload(db, file)
    run = start_run(db, doc)
    out = document_out(doc)  # snapshot as UPLOADED before the job changes it
    submit_run(run.id)
    return out


@router.get("", response_model=DocumentPage)
def list_documents(
    status: str | None = None,
    review_status: str | None = None,
    doc_type: str | None = None,
    q: str | None = Query(None, description="Search file name, supplier or invoice number"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Document).outerjoin(Invoice, Invoice.document_id == Document.id)
    if status:
        stmt = stmt.where(Document.status == status)
    if review_status:
        stmt = stmt.where(Invoice.review_status == review_status)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Document.original_filename.ilike(like), Invoice.supplier_name.ilike(like),
                              Invoice.invoice_number.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    docs = db.scalars(
        stmt.options(selectinload(Document.runs), selectinload(Document.invoice))
        .order_by(Document.uploaded_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return DocumentPage(items=[document_out(d) for d in docs], total=total, page=page, page_size=page_size)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, db: Session = Depends(get_db)):
    return document_out(get_document_or_404(db, document_id))


@router.get("/{document_id}/file")
def get_document_file(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_404(db, document_id)
    path = get_settings().storage_dir / doc.stored_path
    if not path.is_file():
        raise ApiError(404, "FILE_MISSING", "Stored file is missing on disk", {"id": document_id})
    # Served as a download with the stored MIME type; never executed.
    return FileResponse(path, media_type=doc.mime_type, filename=doc.original_filename,
                        content_disposition_type="inline")


@router.get("/{document_id}/runs", response_model=list[RunOut])
def list_document_runs(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_404(db, document_id)
    return [run_out(r) for r in reversed(doc.runs)]


@router.get("/{document_id}/pages/{number}.png")
def get_page_image(document_id: str, number: int, db: Session = Depends(get_db)):
    doc = get_document_or_404(db, document_id)
    path = page_image_path(get_settings().pages_dir, doc.id, number)
    if number < 1 or not path.is_file():
        raise ApiError(404, "PAGE_NOT_FOUND", "Page image not available", {"page": number})
    return FileResponse(path, media_type="image/png")


@router.post("/{document_id}/process", status_code=202, response_model=RunOut)
def reprocess_document(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_404(db, document_id)
    if doc.status in ACTIVE_STATUSES:
        raise ApiError(409, "ALREADY_PROCESSING", "This document is already being processed", {"status": doc.status})
    run = start_run(db, doc)
    out = run_out(run)
    submit_run(run.id)
    return out


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_404(db, document_id)
    if doc.status in ACTIVE_STATUSES:
        raise ApiError(409, "ALREADY_PROCESSING", "Wait for processing to finish before deleting", {"status": doc.status})
    settings = get_settings()
    (settings.storage_dir / doc.stored_path).unlink(missing_ok=True)
    pages_dir = settings.pages_dir / doc.id
    if pages_dir.is_dir():
        for p in pages_dir.iterdir():
            p.unlink(missing_ok=True)
        pages_dir.rmdir()
    db.delete(doc)
    db.commit()
