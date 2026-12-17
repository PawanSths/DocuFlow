"""App settings, read from environment variables or backend/.env."""
import json
import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{(REPO_ROOT / 'data' / 'docuflow.db').as_posix()}"
    storage_dir: Path = REPO_ROOT / "storage"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    max_upload_mb: int = 10
    max_pages: int = 30
    parse_timeout_seconds: int = 300
    process_in_background: bool = True

    llm_provider: str = "fixture"  # fixture | ollama | gemini
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_num_ctx: int = 8192
    ollama_timeout_seconds: int = 600
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    docuflow_allow_hosted_provider: bool = False

    amount_tolerance: Decimal = Decimal("0.01")
    low_ocr_confidence: float = 0.80
    date_dayfirst: bool = True  # how to read ambiguous dates like 03/04/2026 (3 April)
    benchmark_reports_dir: Path = REPO_ROOT / "benchmark" / "reports"

    @property
    def documents_dir(self) -> Path:
        return self.storage_dir / "documents"

    @property
    def pages_dir(self) -> Path:
        return self.storage_dir / "pages"


# Settings the UI may change. They are saved to a small JSON file and override .env values.
# Secrets and the hosted-provider opt-in are deliberately NOT editable from the UI.
EDITABLE_SETTINGS = {
    "llm_provider", "ollama_base_url", "ollama_model", "ollama_num_ctx", "ollama_timeout_seconds",
    "gemini_model", "amount_tolerance", "low_ocr_confidence", "date_dayfirst",
}


def settings_file() -> Path:
    return Path(os.environ.get("SETTINGS_FILE", REPO_ROOT / "data" / "settings.json"))


def load_overrides() -> dict:
    path = settings_file()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if k in EDITABLE_SETTINGS}


def save_overrides(changes: dict) -> Settings:
    merged = {**load_overrides(), **{k: v for k, v in changes.items() if k in EDITABLE_SETTINGS}}
    Settings(**merged)  # raises if a value is invalid, before anything is written
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, indent=2, default=str), encoding="utf-8")
    get_settings.cache_clear()
    return get_settings()


@lru_cache
def get_settings() -> Settings:
    return Settings(**load_overrides())
