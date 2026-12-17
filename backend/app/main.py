"""FastAPI app entry point: `uvicorn app.main:app --reload` (run from backend/)."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import documents, export, invoices, runs, settings as settings_api, stats
from app.api.errors import install_error_handlers
from app.config import get_settings
from app.db.migrate import upgrade_to_head
from app.db.session import SessionLocal
from app.extraction.providers import provider_health
from app.services.pipeline import fail_interrupted_runs


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.documents_dir.mkdir(parents=True, exist_ok=True)
    settings.pages_dir.mkdir(parents=True, exist_ok=True)
    upgrade_to_head()
    fail_interrupted_runs()
    yield


app = FastAPI(title="DocuFlow", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=get_settings().cors_origins, allow_methods=["*"], allow_headers=["*"],
)
install_error_handlers(app)
app.include_router(documents.router)
app.include_router(invoices.router)
app.include_router(export.router)
app.include_router(runs.router)
app.include_router(settings_api.router)
app.include_router(stats.router)


@app.get("/api/health")
def health():
    settings = get_settings()
    db_ok = True
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    provider = provider_health(settings)
    return {"status": "ok" if db_ok and provider["reachable"] and provider["model_installed"] else "degraded",
            "database": db_ok, "llm_provider": settings.llm_provider, "provider": provider}
