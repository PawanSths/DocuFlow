"""LLM output handling with a mocked Ollama HTTP API (no Ollama needed)."""
import json

import httpx
import pytest

from app.config import Settings
from app.extraction.extractor import ExtractionError, extract
from app.extraction.providers import ProviderError, get_provider
from app.extraction.providers.ollama import OllamaProvider
from app.extraction.schemas import get_spec
from app.processing.ir import DocumentIR, Line, Page
from app.services.extraction_store import build_records
from app.validation.rules import FieldState, field_issues
from app.extraction.normalize import to_text

SPEC = get_spec("invoice")
IR = DocumentIR(pages=[Page(number=1, width=600, height=800, lines=[
    Line(text="Invoice No: A-1", bbox=(10, 10, 100, 20)), Line(text="Total 99.50", bbox=(10, 30, 100, 40))])],
    full_text="Invoice No: A-1\nTotal 99.50", method="pdf_text")
GOOD = {"invoice_number_evidence": "Invoice No: A-1", "invoice_number": "A-1",
        "total_amount_evidence": "Total 99.50", "total_amount": 99.5, "line_items": []}


def ollama(responses, requests=None, num_ctx=8192):
    """Ollama provider whose HTTP calls return the given bodies (or raise given exceptions) in order."""
    queue = list(responses)

    def handler(request: httpx.Request):
        if requests is not None:
            requests.append(json.loads(request.content))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json={"message": {"content": item}, "prompt_eval_count": 100, "eval_count": 20})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OllamaProvider("http://ollama.test", "llama3.2:3b", num_ctx, 600, client=client)


def test_request_uses_schema_format_no_thinking_temperature_zero():
    sent = []
    outcome = extract(ollama([json.dumps(GOOD)], sent), SPEC, IR)
    body = sent[0]
    assert body["format"] == SPEC.schema and body["stream"] is False and body["think"] is False
    assert body["options"] == {"temperature": 0, "num_ctx": 8192} and body["model"] == "llama3.2:3b"
    assert outcome.data["invoice_number"] == "A-1" and outcome.attempts == 1
    assert outcome.prompt_tokens == 100 and outcome.completion_tokens == 20


def test_invalid_json_is_retried_once_with_the_error():
    sent = []
    outcome = extract(ollama(["{oops", json.dumps(GOOD)], sent), SPEC, IR)
    assert outcome.attempts == 2 and outcome.data["total_amount"] == 99.5
    assert "not valid JSON" in sent[1]["messages"][-1]["content"]
    assert outcome.prompt_tokens == 200  # summed over both attempts


def test_invalid_twice_fails_with_both_outputs_kept():
    with pytest.raises(ExtractionError, match="invalid after 2 attempts") as err:
        extract(ollama(["nope", '{"line_items": "x"}']), SPEC, IR)
    assert err.value.outcome.raw_outputs == ["nope", '{"line_items": "x"}']


def test_missing_structure_triggers_retry():
    outcome = extract(ollama(['["just", "a", "list"]', json.dumps(GOOD)]), SPEC, IR)
    assert outcome.attempts == 2


def test_timeout_is_a_clear_failure_without_retry():
    with pytest.raises(ExtractionError, match="did not answer within 600 seconds") as err:
        extract(ollama([httpx.ReadTimeout("slow")]), SPEC, IR)
    assert err.value.outcome.attempts == 1


def test_unreachable_and_missing_model_messages():
    with pytest.raises(ExtractionError, match="Is Ollama running"):
        extract(ollama([httpx.ConnectError("refused")]), SPEC, IR)
    with pytest.raises(ExtractionError, match="ollama pull llama3.2:3b"):
        extract(ollama([httpx.Response(404, json={"error": "model not found"})]), SPEC, IR)


def test_document_too_long_is_refused_before_sending():
    sent = []
    with pytest.raises(ExtractionError, match="too long for the model's context window"):
        extract(ollama([json.dumps(GOOD)], sent, num_ctx=2048), SPEC, IR)
    assert sent == []  # never sent a truncated document


def test_hallucinated_fields_invalid_numbers_and_nulls_are_handled():
    output = {**GOOD, "ceo_name": "Bob", "subtotal": "lots", "subtotal_evidence": "Subtotal lots",
              "supplier_name": "Made Up Ltd", "supplier_name_evidence": "Made Up Ltd", "due_date": None}
    outcome = extract(ollama([json.dumps(output)]), SPEC, IR)
    assert outcome.ignored_keys == ["ceo_name"]
    records = {r.path: r for r in build_records(outcome.data, SPEC, IR, dayfirst=True)}
    assert records["subtotal"].value is None and records["subtotal"].invalid
    assert records["due_date"].value is None and not records["due_date"].invalid
    assert records["invoice_number"].match.match_type == "exact"
    states = [FieldState(r.path, None if r.raw is None else str(r.raw), to_text(r.value), r.value_type, "model_extraction",
                         match_type=r.match.match_type) for r in records.values()]
    issues = {(i["field_path"], i["rule_code"]) for i in field_issues(states, set(), set(), 0.8)}
    assert ("subtotal", "INVALID_NUMBER") in issues
    assert ("supplier_name", "UNSUPPORTED_VALUE") in issues
    assert ("invoice_number", "UNSUPPORTED_VALUE") not in issues


def test_gemini_stays_disabled_without_explicit_opt_in():
    with pytest.raises(ProviderError, match="Gemini is disabled"):
        get_provider(Settings(llm_provider="gemini", gemini_api_key="k", docuflow_allow_hosted_provider=False))
    with pytest.raises(ProviderError, match="Gemini is disabled"):
        get_provider(Settings(llm_provider="gemini", gemini_api_key=None, docuflow_allow_hosted_provider=True))


def test_default_provider_is_fixture():
    assert get_provider(Settings()).name == "fixture"
