"""Find where an evidence quote appears in the DocumentIR: exact match first, then fuzzy (>= 85)."""
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.extraction.layout import group_rows
from app.processing.ir import DocumentIR, Line, Page

FUZZY_THRESHOLD = 85
MIN_FUZZY_LENGTH = 4  # very short quotes match almost anything fuzzily


@dataclass
class EvidenceMatch:
    match_type: str  # exact | fuzzy | not_found
    score: float | None = None
    page_number: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    confidence: float | None = None  # lowest OCR score of the matched lines; None for PDF text


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def _page_index(page: Page) -> tuple[str, list[tuple[int, int, Line]]]:
    """Page text in the same row order the model saw, plus (start, end, line) spans."""
    parts, spans, pos = [], [], 0
    for line in (ln for row in group_rows(page.lines) for ln in row):
        text = _norm(line.text)
        spans.append((pos, pos + len(text), line))
        parts.append(text)
        pos += len(text) + 1
    return " ".join(parts), spans


def _result(page: Page, spans, start: int, end: int, match_type: str, score: float) -> EvidenceMatch:
    lines = [ln for s, e, ln in spans if s < end and e > start] or [spans[0][2]]
    bbox = (min(ln.bbox[0] for ln in lines), min(ln.bbox[1] for ln in lines),
            max(ln.bbox[2] for ln in lines), max(ln.bbox[3] for ln in lines))
    scores = [ln.confidence for ln in lines if ln.confidence is not None]
    return EvidenceMatch(match_type, round(score, 1), page.number, bbox, min(scores) if scores else None)


def locate(quote: str | None, ir: DocumentIR) -> EvidenceMatch:
    if not quote or not quote.strip():
        return EvidenceMatch("not_found")
    needle = _norm(quote)
    indexed = [(page, *_page_index(page)) for page in ir.pages if page.lines]
    for page, text, spans in indexed:
        pos = text.find(needle)
        if pos >= 0:
            return _result(page, spans, pos, pos + len(needle), "exact", 100.0)
    if len(needle) < MIN_FUZZY_LENGTH:
        return EvidenceMatch("not_found")
    best = None
    for page, text, spans in indexed:
        align = fuzz.partial_ratio_alignment(needle, text)
        if align and align.score >= FUZZY_THRESHOLD and (best is None or align.score > best[1].score):
            best = (page, align, spans)
    if best:
        page, align, spans = best
        return _result(page, spans, align.dest_start, align.dest_end, "fuzzy", align.score)
    return _covered_by_lines(needle, indexed)


def _covered_by_lines(needle: str, indexed) -> EvidenceMatch:
    """A quote that joins lines separated by another column's text (e.g. a two-line address beside
    the invoice details) is found by covering it with whole lines from one page."""
    total = len(needle.replace(" ", ""))
    for page, _, spans in indexed:
        rest, used = needle, []
        # Longest lines first: a short line elsewhere on the page ("12345" from "Order Number 12345")
        # must not consume part of the quote that a longer, real line ("Your City AZ 12345") covers.
        for _, _, line in sorted(spans, key=lambda s: -len(s[2].text)):
            text = _norm(line.text)
            if len(text) >= 3 and text in rest:
                rest = rest.replace(text, " ", 1)
                used.append(line)
        coverage = 1 - len(rest.replace(" ", "")) / total
        if used and coverage * 100 >= FUZZY_THRESHOLD:
            line_spans = [(0, 1, ln) for ln in used]
            return _result(page, line_spans, 0, 1, "fuzzy", coverage * 100)
    return EvidenceMatch("not_found")
