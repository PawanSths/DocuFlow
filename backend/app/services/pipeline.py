"""Runs one extraction run through the pipeline stages and records every status change."""
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.base import utcnow
from app.db.models import Document, ExtractionRun
from app.db.session import SessionLocal
from app.extraction.extractor import ExtractionError, extract
from app.extraction.providers import ProviderError, get_provider
from app.extraction.schemas import get_spec
from app.processing import ocr
from app.processing.ir import DocumentIR
from app.processing.parser import ParseError, parse_document
from app.services.extraction_store import save_extraction
from app.validation.service import revalidate

log = logging.getLogger(__name__)

ACTIVE_STATUSES = ("UPLOADED", "PARSING", "EXTRACTING")


def _set_status(db: Session, run: ExtractionRun, status: str, error: str | None = None) -> None:
    run.status = status
    run.document.status = status
    run.error_message = error
    run.document.error_message = error
    db.commit()


def _fail(db: Session, run: ExtractionRun, status: str, error: str) -> None:
    run.finished_at = utcnow()
    _set_status(db, run, status, error)


def parse_stage(db: Session, run: ExtractionRun) -> bool:
    settings = get_settings()
    doc = run.document
    _set_status(db, run, "PARSING")
    started = time.monotonic()
    try:
        ir = parse_document(settings.storage_dir / doc.stored_path, doc.mime_type, doc.id, settings.pages_dir,
                            ocr.get_ocr_engine, settings.max_pages, settings.parse_timeout_seconds)
    except ParseError as exc:
        run.parse_seconds = round(time.monotonic() - started, 3)
        _fail(db, run, "PARSE_FAILED", str(exc))
        return False
    run.parse_seconds = round(time.monotonic() - started, 3)
    run.document_ir = ir.model_dump(mode="json")
    run.parse_method = ir.method
    run.ocr_engine = ocr.RapidOcrEngine.name if ir.method != "pdf_text" else None
    doc.page_count = len(ir.pages)
    _set_status(db, run, "PARSED")
    return True


def extract_stage(db: Session, run: ExtractionRun) -> bool:
    settings = get_settings()
    _set_status(db, run, "EXTRACTING")
    try:
        spec = get_spec(run.document.doc_type)
        provider = get_provider(settings)
    except (KeyError, ProviderError) as exc:
        _fail(db, run, "EXTRACTION_FAILED", str(exc))
        return False
    run.provider, run.model_name, run.prompt_version = provider.name, provider.model_name, spec.prompt_version
    db.commit()
    ir = DocumentIR.model_validate(run.document_ir)
    try:
        outcome = extract(provider, spec, ir)
    except ExtractionError as exc:
        _record_outcome(run, exc.outcome)
        _fail(db, run, "EXTRACTION_FAILED", str(exc))
        return False
    _record_outcome(run, outcome)
    invoice = save_extraction(db, run, spec, outcome.data, ir, settings.date_dayfirst)
    _set_status(db, run, "EXTRACTED")
    revalidate(db, invoice)
    _set_status(db, run, "VALIDATED")
    return True


def _record_outcome(run: ExtractionRun, outcome) -> None:
    run.extract_seconds = outcome.seconds
    run.prompt_tokens, run.completion_tokens = outcome.prompt_tokens, outcome.completion_tokens
    if outcome.raw_outputs:  # keep every attempt so failures can be inspected
        run.raw_model_output = outcome.raw_outputs[0] if len(outcome.raw_outputs) == 1 else \
            "\n\n----- retry -----\n\n".join(outcome.raw_outputs)


def process_run(run_id: str) -> None:
    """Entry point used by the job runner. Never raises: failures are stored on the run."""
    with SessionLocal() as db:
        run = db.get(ExtractionRun, run_id)
        if run is None:
            return
        try:
            if not parse_stage(db, run) or not extract_stage(db, run):
                return
            run.finished_at = utcnow()
            db.commit()
        except Exception as exc:  # unexpected bug: record it instead of leaving the run stuck
            log.exception("Run %s crashed", run_id)
            db.rollback()
            failed = "PARSE_FAILED" if run.status in ("UPLOADED", "PARSING") else "EXTRACTION_FAILED"
            _fail(db, run, failed, f"Unexpected error: {exc}")


def start_run(db: Session, doc: Document) -> ExtractionRun:
    run = ExtractionRun(document_id=doc.id, status="UPLOADED")
    db.add(run)
    doc.status, doc.error_message = "UPLOADED", None
    db.commit()
    db.refresh(doc)
    return run


def fail_interrupted_runs() -> None:
    """On startup, runs left mid-way by a crash or restart are marked failed, not left 'in progress'."""
    with SessionLocal() as db:
        for run in db.scalars(select(ExtractionRun).where(ExtractionRun.status.in_(ACTIVE_STATUSES))):
            failed = "EXTRACTION_FAILED" if run.status == "EXTRACTING" else "PARSE_FAILED"
            _fail(db, run, failed, "Interrupted by a server restart; use Re-run to process again")
