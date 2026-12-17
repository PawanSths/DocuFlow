"""Background job runner: one worker thread, so heavy OCR/LLM work never runs twice at once."""
from concurrent.futures import ThreadPoolExecutor

from app.config import get_settings
from app.services.pipeline import process_run

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="docuflow-job")


def submit_run(run_id: str) -> None:
    if get_settings().process_in_background:
        _executor.submit(process_run, run_id)
    else:  # tests: run inline so results are ready when the request returns
        process_run(run_id)
