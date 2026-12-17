"""Read and change runtime settings. Secrets never leave the server; only whether they are set."""
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, ValidationError

from app.api.errors import ApiError
from app.config import get_settings, save_overrides
from app.extraction.providers import hosted_allowed, provider_health

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsOut(BaseModel):
    llm_provider: str
    ollama_base_url: str
    ollama_model: str
    ollama_num_ctx: int
    ollama_timeout_seconds: int
    gemini_model: str
    gemini_available: bool
    amount_tolerance: Decimal
    low_ocr_confidence: float
    date_dayfirst: bool
    max_upload_mb: int
    max_pages: int
    provider_status: dict


class SettingsUpdate(BaseModel):
    llm_provider: Literal["fixture", "ollama", "gemini"] | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = Field(None, min_length=1)
    ollama_num_ctx: int | None = Field(None, ge=2048, le=131072)
    ollama_timeout_seconds: int | None = Field(None, ge=30, le=3600)
    gemini_model: str | None = Field(None, min_length=1)
    amount_tolerance: Decimal | None = Field(None, ge=0, le=100)
    low_ocr_confidence: float | None = Field(None, ge=0, le=1)
    date_dayfirst: bool | None = None


def _out() -> SettingsOut:
    s = get_settings()
    return SettingsOut(
        llm_provider=s.llm_provider, ollama_base_url=s.ollama_base_url, ollama_model=s.ollama_model,
        ollama_num_ctx=s.ollama_num_ctx, ollama_timeout_seconds=s.ollama_timeout_seconds,
        gemini_model=s.gemini_model, gemini_available=hosted_allowed(s), amount_tolerance=s.amount_tolerance,
        low_ocr_confidence=s.low_ocr_confidence, date_dayfirst=s.date_dayfirst, max_upload_mb=s.max_upload_mb,
        max_pages=s.max_pages, provider_status=provider_health(s),
    )


@router.get("", response_model=SettingsOut)
def read_settings():
    return _out()


@router.put("", response_model=SettingsOut)
def update_settings(update: SettingsUpdate):
    changes = update.model_dump(exclude_none=True, mode="json")
    if changes.get("llm_provider") == "gemini" and not hosted_allowed(get_settings()):
        raise ApiError(400, "HOSTED_PROVIDER_DISABLED",
                       "Gemini needs GEMINI_API_KEY and DOCUFLOW_ALLOW_HOSTED_PROVIDER=true in backend/.env")
    try:
        save_overrides(changes)
    except ValidationError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Invalid settings", str(exc)) from exc
    return _out()
