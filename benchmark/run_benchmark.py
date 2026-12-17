"""Run the real DocuFlow pipeline over the synthetic invoices and score it against ground truth.

    backend\\.venv\\Scripts\\python benchmark\\run_benchmark.py --provider fixture
    backend\\.venv\\Scripts\\python benchmark\\run_benchmark.py --provider ollama --limit 5

Each run uses a throwaway database and storage folder, so your real documents are untouched.
Writes benchmark/reports/benchmark-<provider>-<timestamp>.json and .md. Numbers come only from this run.
"""
import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
sys.path.insert(0, str(ROOT))

from metrics import evaluate  # noqa: E402

MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg"}


def main_db_correction_rate(url: str) -> dict | None:
    """Human correction rate from the user's real database (read only), if it exists."""
    from sqlalchemy.orm import Session

    from app.db.session import make_engine
    from app.services.analytics import human_correction_rate

    if url.startswith("sqlite:///") and not Path(url.removeprefix("sqlite:///")).is_file():
        return None
    engine = make_engine(url)
    try:
        with Session(engine) as db:
            return human_correction_rate(db)
    except Exception:
        return None
    finally:
        engine.dispose()


def run(provider: str, limit: int | None, only: list[str] | None) -> Path:
    truths = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "ground_truth").glob("*.json"))]
    if not truths:
        sys.exit("No ground truth found. Run benchmark/generate_invoices.py first.")
    if only:
        truths = [t for t in truths if t["id"] in only]
    if limit:
        truths = truths[:limit]

    from app.config import Settings
    main_db_url = Settings().database_url  # the user's real DB, read before switching to the throwaway one

    work = Path(tempfile.mkdtemp(prefix="docuflow-bench-"))
    os.environ.update({
        "DATABASE_URL": f"sqlite:///{(work / 'bench.db').as_posix()}", "STORAGE_DIR": str(work / "storage"),
        "SETTINGS_FILE": str(work / "settings.json"), "LLM_PROVIDER": provider, "PROCESS_IN_BACKGROUND": "false",
    })
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.db.models import ExtractionRun
    from app.db.session import SessionLocal
    from app.extraction.providers import ProviderError, get_provider
    from app.main import app

    get_settings.cache_clear()
    try:
        model_name = get_provider(get_settings()).model_name
    except ProviderError as exc:
        sys.exit(f"Provider '{provider}' is not available: {exc}")

    docs = []
    with TestClient(app) as client:
        for n, t in enumerate(truths, 1):
            path = ROOT / "invoices" / t["file"]
            started = time.monotonic()
            r = client.post("/api/documents", files={"file": (path.name, path.read_bytes(), MIME[path.suffix])})
            if r.status_code != 201:
                sys.exit(f"Upload of {path.name} failed: {r.text}")
            doc = client.get(f"/api/documents/{r.json()['id']}").json()
            run_info = client.get(f"/api/runs/{doc['latest_run_id']}").json()
            total = round(time.monotonic() - started, 3)
            with SessionLocal() as db:
                raw = db.get(ExtractionRun, run_info["id"]).raw_model_output or ""
            ok = doc["status"] == "VALIDATED" and doc["invoice_id"] is not None
            fields, evidence, items = {}, {}, []
            if ok:
                detail = client.get(f"/api/invoices/{doc['invoice_id']}").json()
                fields = {f["path"]: f["value"] for f in detail["fields"]}
                evidence = {f["path"]: (f["evidence"] or {}).get("match_type") for f in detail["fields"]}
                items = [{k: v["value"] for k, v in li["fields"].items()} for li in detail["line_items"]]
            docs.append({
                "truth": t, "ok": ok, "status": doc["status"], "error": doc["error_message"],
                "fields": fields, "evidence": evidence, "items": items,
                "attempts": raw.count("----- retry -----") + 1 if raw else (1 if ok else 0),
                "timings": {"parse": run_info["parse_seconds"], "extract": run_info["extract_seconds"], "total": total},
                "tokens": {"prompt": run_info["prompt_tokens"], "completion": run_info["completion_tokens"]},
            })
            print(f"[{n}/{len(truths)}] {t['id']:8} {doc['status']:18} {total:7.2f}s"
                  + (f"  {doc['error_message']}" if doc["error_message"] else ""), flush=True)
    shutil.rmtree(work, ignore_errors=True)

    metrics = evaluate(docs)
    generated = datetime.now(timezone.utc)
    report = {
        "meta": {
            "provider": provider, "model": model_name, "prompt_version": run_info.get("prompt_version"),
            "generated_at": generated.isoformat(timespec="seconds"), "dataset": "synthetic (benchmark/ground_truth)",
            "documents": len(docs), "subset": bool(limit or only),
            "machine": {"platform": platform.platform(), "cpu_count": os.cpu_count(), "python": platform.python_version()},
            "cost_note": "Local providers cost 0. Gemini free tier: token counts only, no charge recorded.",
        },
        "metrics": metrics,
        "human_correction_rate": main_db_correction_rate(main_db_url),
    }
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    stem = f"benchmark-{provider}-{generated.strftime('%Y%m%d-%H%M%S')}"
    (out_dir / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(markdown(report), encoding="utf-8")
    return out_dir / f"{stem}.md"


def pct(v) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def markdown(report: dict) -> str:
    meta, m = report["meta"], report["metrics"]
    t = m["timing_seconds"]
    hcr = report["human_correction_rate"]
    lines = [
        f"# DocuFlow benchmark: {meta['provider']} ({meta['model']})",
        "",
        f"Generated {meta['generated_at']} on {meta['machine']['platform']} ({meta['machine']['cpu_count']} logical CPUs). "
        f"Dataset: {meta['documents']} synthetic invoices{' (subset)' if meta['subset'] else ''}. Prompt {meta['prompt_version']}.",
        "",
        "| Metric | Value |", "|---|---|",
        f"| Documents processed / failed | {m['succeeded']} / {m['failed']} |",
        f"| Field exact match | {pct(m['field_exact_match']['accuracy'])} ({m['field_exact_match']['correct']}/{m['field_exact_match']['total']}) |",
        f"| Date accuracy | {pct(m['date_accuracy']['accuracy'])} |",
        f"| Numeric accuracy (±0.01) | {pct(m['numeric_accuracy']['accuracy'])} |",
        f"| Text field accuracy | {pct(m['text_accuracy']['accuracy'])} |",
        f"| Line items precision / recall / F1 | {pct(m['line_items']['precision'])} / {pct(m['line_items']['recall'])} / {pct(m['line_items']['f1'])} |",
        f"| Schema-valid: first try / after retry / failed | {m['schema_validity']['first_try']} / {m['schema_validity']['after_retry']} / {m['schema_validity']['failed']} |",
        f"| Missing-field detection | {pct(m['missing_field_detection']['accuracy'])} |",
        f"| Unsupported-value rate | {pct(m['unsupported_value_rate']['rate'])} |",
        f"| Time per document avg / p95 | {t['total']['avg']} s / {t['total']['p95']} s (parse avg {t['parse']['avg']} s, extract avg {t['extract']['avg']} s) |",
        f"| Tokens per document (prompt / completion) | {m['tokens_per_document']['prompt_avg'] or 0} / {m['tokens_per_document']['completion_avg'] or 0} |",
        f"| Cost per document | {'0 (local)' if meta['provider'] != 'gemini' else 'free tier, see token counts'} |",
        f"| Human correction rate (your real reviews) | {pct(hcr['rate']) if hcr and hcr['rate'] is not None else 'no reviews yet'} |",
        "", "## Accuracy by group", "", "| Group | Documents | Field accuracy |", "|---|---|---|",
        *[f"| {k} | {v['documents']} | {pct(v['accuracy'])} |" for k, v in m["groups"].items()],
        "", "## Per-field accuracy", "", "| Field | Correct / present | Accuracy |", "|---|---|---|",
        *[f"| {f} | {v['correct']}/{v['total']} | {pct(v['accuracy'])} |" for f, v in m["per_field"].items() if v["total"]],
        "", "## Documents", "", "| Id | Layout | Scanned | Status | Field accuracy | Line items | Seconds |",
        "|---|---|---|---|---|---|---|",
        *[f"| {d['id']} | {d['layout']} | {'yes' if d['scanned'] else 'no'} | {d['status']} | {pct(d['field_accuracy'])} "
          f"| {d['line_items_matched']} | {d['seconds']} |" for d in m["per_document"]],
        "", "## Method", "",
        "Field exact match counts fields present in the ground truth; text is compared ignoring case, spaces and punctuation, "
        "dates must be the same day, amounts must match within 0.01. A failed extraction counts all its fields as wrong. "
        "Missing-field detection counts absent fields left null (successful extractions only). Line items are matched greedily "
        "(description similarity >= 80 and equal quantity, unit price and line total). The documents are synthetic, so real "
        "invoices may score differently. The fixture rules and these synthetic invoices were written in the same project, "
        "so fixture scores are likely optimistic; treat them as a regression check, not as real-world accuracy.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=["fixture", "ollama", "gemini"], default="fixture")
    parser.add_argument("--limit", type=int, help="only the first N documents")
    parser.add_argument("--only", nargs="*", help="only these ids, e.g. inv_001 scan_02")
    args = parser.parse_args()
    print(f"Report written: {run(args.provider, args.limit, args.only)}")
