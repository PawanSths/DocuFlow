"""Local LLM through Ollama's /api/chat with a JSON-schema `format` (grammar-constrained output)."""
import httpx

from app.extraction.prompt import estimate_tokens
from app.extraction.providers.base import ProviderError, ProviderResult
from app.processing.ir import DocumentIR


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, num_ctx: int, timeout_seconds: float,
                 client: httpx.Client | None = None):
        self.base_url, self.model_name, self.num_ctx = base_url.rstrip("/"), model, num_ctx
        self.timeout = timeout_seconds
        self._client = client

    def complete(self, messages: list[dict], schema: dict, ir: DocumentIR) -> ProviderResult:
        estimated = estimate_tokens(messages, schema)
        if estimated > self.num_ctx:
            raise ProviderError(
                f"Document is too long for the model's context window (about {estimated} tokens needed, "
                f"OLLAMA_NUM_CTX={self.num_ctx}). Increase OLLAMA_NUM_CTX; the document was not sent truncated.")
        payload = {
            "model": self.model_name, "messages": messages, "format": schema, "stream": False, "think": False,
            "options": {"temperature": 0, "num_ctx": self.num_ctx},
        }
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            response = client.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Ollama did not answer within {self.timeout:.0f} seconds") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach Ollama at {self.base_url}. Is Ollama running?") from exc
        finally:
            if self._client is None:
                client.close()
        if response.status_code == 404:
            raise ProviderError(f"Ollama model '{self.model_name}' is not installed. Run: ollama pull {self.model_name}")
        if response.status_code >= 400:
            raise ProviderError(f"Ollama returned HTTP {response.status_code}: {response.text[:300]}")
        try:
            body = response.json()
            text = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("Ollama returned an unexpected response shape") from exc
        return ProviderResult(text=text, prompt_tokens=body.get("prompt_eval_count"),
                              completion_tokens=body.get("eval_count"))


def ollama_health(base_url: str, model: str, timeout: float = 3.0) -> dict:
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
        r.raise_for_status()
        names = [m.get("name") for m in r.json().get("models", [])]
    except Exception:
        return {"reachable": False, "model_installed": False, "message": f"Ollama is not reachable at {base_url}"}
    installed = model in names or f"{model}:latest" in names
    return {"reachable": True, "model_installed": installed,
            "message": "Ready" if installed else f"Model not installed. Run: ollama pull {model}"}
