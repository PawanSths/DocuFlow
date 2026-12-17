"""Extraction run status (polled by the upload page) and the parsed text of a run."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.errors import ApiError, not_found
from app.api.schemas import RunOut, RunText
from app.db.models import ExtractionRun
from app.db.session import get_db

router = APIRouter(prefix="/api/runs", tags=["runs"])


def run_out(run: ExtractionRun) -> RunOut:
    out = RunOut.model_validate(run)
    out.page_count = run.document.page_count
    return out


def get_run_or_404(db: Session, run_id: str) -> ExtractionRun:
    run = db.get(ExtractionRun, run_id)
    if not run:
        raise not_found("Run", run_id)
    return run


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)):
    return run_out(get_run_or_404(db, run_id))


@router.get("/{run_id}/text", response_model=RunText)
def get_run_text(run_id: str, db: Session = Depends(get_db)):
    run = get_run_or_404(db, run_id)
    if not run.document_ir:
        raise ApiError(404, "NO_TEXT", "This run has no parsed text", {"status": run.status})
    ir = run.document_ir
    return RunText(run_id=run.id, method=run.parse_method, full_text=ir["full_text"], pages=ir["pages"],
                   errors=ir.get("errors", []))
