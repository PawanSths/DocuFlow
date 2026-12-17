"""Builds the chat messages sent to an LLM provider."""
import json

from app.extraction.layout import layout_text
from app.extraction.schemas import DocTypeSpec
from app.processing.ir import DocumentIR

CHARS_PER_TOKEN = 3.0  # deliberately pessimistic estimate, so we never overflow the context window
OUTPUT_TOKEN_RESERVE = 2000


def build_messages(spec: DocTypeSpec, ir: DocumentIR) -> list[dict]:
    module = spec.module
    example = json.dumps(module.example_output(), ensure_ascii=False)
    return [
        {"role": "system", "content": module.SYSTEM_PROMPT},
        {"role": "user", "content": f"Document:\n{module.EXAMPLE_DOCUMENT}"},
        {"role": "assistant", "content": example},
        {"role": "user", "content": f"Document:\n{layout_text(ir)}"},
    ]


def retry_messages(messages: list[dict], bad_output: str, error: str) -> list[dict]:
    return [
        *messages,
        {"role": "assistant", "content": bad_output[:4000]},
        {"role": "user", "content": f"Your previous answer was invalid: {error}. "
                                    "Return only one valid JSON object that matches the schema."},
    ]


def estimate_tokens(messages: list[dict], schema: dict | None = None) -> int:
    chars = sum(len(m["content"]) for m in messages) + (len(json.dumps(schema)) if schema else 0)
    return int(chars / CHARS_PER_TOKEN) + OUTPUT_TOKEN_RESERVE
