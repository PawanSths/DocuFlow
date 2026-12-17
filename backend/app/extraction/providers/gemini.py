"""Optional hosted provider (Google Gemini). Sends document TEXT to Google, so it only activates when
GEMINI_API_KEY is set AND DOCUFLOW_ALLOW_HOSTED_PROVIDER=true. Free-tier data may be reviewed by Google."""
from app.extraction.providers.base import ProviderError, ProviderResult
from app.processing.ir import DocumentIR


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str):
        try:
            from google import genai  # optional dependency
        except ImportError as exc:
            raise ProviderError("google-genai is not installed (pip install google-genai)") from exc
        self.model_name = model
        self._client = genai.Client(api_key=api_key)

    def complete(self, messages: list[dict], schema: dict, ir: DocumentIR) -> ProviderResult:
        from google.genai import types

        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            types.Content(role="model" if m["role"] == "assistant" else "user", parts=[types.Part(text=m["content"])])
            for m in messages if m["role"] != "system"
        ]
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0, response_mime_type="application/json",
            response_json_schema=schema,  # same flat JSON schema as Ollama (JSON-Schema form of response_schema)
        )
        try:
            response = self._client.models.generate_content(model=self.model_name, contents=contents, config=config)
        except Exception as exc:
            raise ProviderError(f"Gemini request failed: {exc}") from exc
        usage = response.usage_metadata
        return ProviderResult(
            text=response.text or "",
            prompt_tokens=getattr(usage, "prompt_token_count", None),
            completion_tokens=getattr(usage, "candidates_token_count", None),
        )
