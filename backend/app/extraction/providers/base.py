"""The interface every extraction provider implements."""
from dataclasses import dataclass
from typing import Protocol

from app.processing.ir import DocumentIR


@dataclass
class ProviderResult:
    text: str  # raw model output; should be one JSON object
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class ProviderError(Exception):
    """The provider could not produce an answer (unreachable, timeout, quota, context too small)."""


class LLMProvider(Protocol):
    name: str
    model_name: str

    def complete(self, messages: list[dict], schema: dict, ir: DocumentIR) -> ProviderResult:
        ...
