"""Calls the provider, checks the output shape, retries once with the error, or fails clearly."""
import json
import re
import time
from dataclasses import dataclass, field

from app.extraction.prompt import build_messages, retry_messages
from app.extraction.providers.base import LLMProvider, ProviderError
from app.extraction.schemas import DocTypeSpec
from app.processing.ir import DocumentIR

MAX_ATTEMPTS = 2


class OutputError(ValueError):
    """The model answered, but not with a usable JSON object."""


class ExtractionError(Exception):
    def __init__(self, message: str, outcome: "ExtractionOutcome"):
        super().__init__(message)
        self.outcome = outcome


@dataclass
class ExtractionOutcome:
    data: dict = field(default_factory=dict)
    raw_outputs: list[str] = field(default_factory=list)
    attempts: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    seconds: float = 0.0
    ignored_keys: list[str] = field(default_factory=list)

    def add_tokens(self, prompt: int | None, completion: int | None) -> None:
        if prompt is not None:
            self.prompt_tokens = (self.prompt_tokens or 0) + prompt
        if completion is not None:
            self.completion_tokens = (self.completion_tokens or 0) + completion


def _strip_fences(text: str) -> str:
    match = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return match.group(1) if match else text


def parse_output(text: str, spec: DocTypeSpec) -> tuple[dict, list[str]]:
    """Returns (clean data, ignored unknown keys). Raises OutputError for anything structurally wrong."""
    try:
        data = json.loads(_strip_fences(text).strip())
    except (json.JSONDecodeError, TypeError) as exc:
        raise OutputError(f"not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise OutputError("the top level must be a JSON object")
    props = spec.schema["properties"]
    item_keys = list(props["line_items"]["items"]["properties"])
    clean: dict = {}
    for key in props:
        if key == "line_items":
            continue
        value = data.get(key)
        if isinstance(value, (dict, list)):
            raise OutputError(f"'{key}' must be a single value, not {type(value).__name__}")
        clean[key] = value
    items = data.get("line_items")
    if items is None:
        items = []
    if not isinstance(items, list):
        raise OutputError("'line_items' must be a list")
    clean["line_items"] = []
    for n, item in enumerate(items):
        if not isinstance(item, dict):
            raise OutputError(f"line_items[{n}] must be an object")
        for key in item_keys:
            if isinstance(item.get(key), (dict, list)):
                raise OutputError(f"line_items[{n}].{key} must be a single value")
        clean["line_items"].append({k: item.get(k) for k in item_keys})
    ignored = sorted(set(data) - set(props))
    return clean, ignored


def extract(provider: LLMProvider, spec: DocTypeSpec, ir: DocumentIR) -> ExtractionOutcome:
    outcome = ExtractionOutcome()
    messages = build_messages(spec, ir)
    started = time.monotonic()
    try:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            outcome.attempts = attempt
            try:
                result = provider.complete(messages, spec.schema, ir)
            except ProviderError as exc:
                raise ExtractionError(str(exc), outcome) from exc
            outcome.raw_outputs.append(result.text)
            outcome.add_tokens(result.prompt_tokens, result.completion_tokens)
            try:
                outcome.data, outcome.ignored_keys = parse_output(result.text, spec)
                return outcome
            except OutputError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise ExtractionError(f"Model output was invalid after {attempt} attempts: {exc}", outcome) from exc
                messages = retry_messages(messages, result.text, str(exc))
    finally:
        outcome.seconds = round(time.monotonic() - started, 3)
    raise AssertionError("unreachable")
