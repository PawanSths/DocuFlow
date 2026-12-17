"""Pick the configured provider. Fixture is the default and needs nothing installed."""
from app.config import Settings
from app.extraction.providers.base import LLMProvider, ProviderError
from app.extraction.providers.fixture import FixtureProvider
from app.extraction.providers.ollama import OllamaProvider, ollama_health

PROVIDERS = ("fixture", "ollama", "gemini")


def hosted_allowed(settings: Settings) -> bool:
    return bool(settings.gemini_api_key) and settings.docuflow_allow_hosted_provider


def get_provider(settings: Settings) -> LLMProvider:
    name = settings.llm_provider
    if name == "ollama":
        return OllamaProvider(settings.ollama_base_url, settings.ollama_model, settings.ollama_num_ctx,
                              settings.ollama_timeout_seconds)
    if name == "gemini":
        if not hosted_allowed(settings):
            raise ProviderError("Gemini is disabled: set GEMINI_API_KEY and DOCUFLOW_ALLOW_HOSTED_PROVIDER=true in backend/.env")
        from app.extraction.providers.gemini import GeminiProvider
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    if name == "fixture":
        return FixtureProvider()
    raise ProviderError(f"Unknown provider '{name}'")


def provider_health(settings: Settings) -> dict:
    name = settings.llm_provider
    if name == "ollama":
        return {"provider": name, "model": settings.ollama_model,
                **ollama_health(settings.ollama_base_url, settings.ollama_model)}
    if name == "gemini":
        ok = hosted_allowed(settings)
        return {"provider": name, "model": settings.gemini_model, "reachable": ok, "model_installed": ok,
                "message": "Enabled (not checked online)" if ok else "Disabled: API key or opt-in flag missing"}
    return {"provider": "fixture", "model": FixtureProvider.model_name, "reachable": True, "model_installed": True,
            "message": "Built-in rules, always available"}


__all__ = ["PROVIDERS", "ProviderError", "get_provider", "provider_health", "hosted_allowed"]
