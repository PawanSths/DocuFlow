from app.extraction.evidence import locate
from app.extraction.layout import layout_text
from app.extraction.prompt import build_messages, estimate_tokens
from app.extraction.schemas import get_spec
from app.processing.ir import DocumentIR, Line, Page


def ir_with(lines, method="pdf_text", pages=1) -> DocumentIR:
    ps = [Page(number=n + 1, width=600, height=800, lines=lines, method=method) for n in range(pages)]
    return DocumentIR(pages=ps, full_text="", method=method)


ROW = [
    Line(text="Consulting hours", bbox=(50, 240, 150, 252)),
    Line(text="8", bbox=(300, 240, 306, 252)),
    Line(text="100.00", bbox=(370, 240, 400, 252)),
    Line(text="800.00", bbox=(470, 240, 500, 252)),
]
HEADER = [Line(text="Invoice No: GX-42", bbox=(380, 80, 480, 92))]


def test_layout_text_has_page_markers_and_aligned_columns():
    text = layout_text(ir_with(HEADER + ROW, pages=2))
    assert text.startswith("=== PAGE 1 ===") and "=== PAGE 2 ===" in text
    row = next(r for r in text.splitlines() if "Consulting" in r)
    assert row.index("8") > row.index("hours") + 2  # separated by spaces, not glued
    assert row.index("800.00") > row.index("100.00")


def test_prompt_messages_include_one_example_and_document():
    msgs = build_messages(get_spec("invoice"), ir_with(HEADER))
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert "GX-42" in msgs[-1]["content"] and "NW-1042" in msgs[2]["content"]
    assert estimate_tokens(msgs) > 2000  # includes the output reserve


def test_exact_match_is_case_and_space_insensitive():
    m = locate("invoice no:   gx-42", ir_with(HEADER + ROW))
    assert m.match_type == "exact" and m.page_number == 1 and m.bbox == (380, 80, 480, 92)


def test_quote_spanning_a_table_row_unions_boxes():
    m = locate("Consulting hours 8 100.00 800.00", ir_with(HEADER + ROW))
    assert m.match_type == "exact" and m.bbox == (50, 240, 500, 252)


def test_fuzzy_match_tolerates_ocr_typos():
    ocr = [Line(text="Invoice N0: GX-2O26-0042", bbox=(10, 10, 200, 30), confidence=0.71)]
    m = locate("Invoice No: GX-2026-0042", ir_with(ocr, method="ocr"))
    assert m.match_type == "fuzzy" and m.score >= 85 and m.confidence == 0.71


def test_multi_line_quote_split_by_another_column():
    lines = [Line(text="221B Baker Street", bbox=(50, 80, 150, 92)),
             Line(text="Invoice No: GX-2026-0042", bbox=(380, 80, 500, 92)),
             Line(text="London NW1 6XE", bbox=(50, 94, 140, 106))]
    m = locate("221B Baker Street London NW1 6XE", ir_with(lines))
    assert m.match_type == "fuzzy" and m.bbox == (50, 80, 150, 106)


def test_short_line_elsewhere_does_not_steal_part_of_the_quote():
    # Real-world case: the supplier address ends in "12345", and so does "Order Number 12345".
    lines = [Line(text="Order Number", bbox=(380, 60, 450, 72)), Line(text="12345", bbox=(470, 60, 500, 72)),
             Line(text="Suite 5A-1204", bbox=(50, 80, 130, 92)), Line(text="Invoice Date", bbox=(380, 80, 450, 92)),
             Line(text="123 Somewhere Street", bbox=(50, 94, 160, 106)), Line(text="Due Date", bbox=(380, 94, 430, 106)),
             Line(text="Your City AZ 12345", bbox=(50, 108, 150, 120))]
    m = locate("Suite 5A-1204 123 Somewhere Street Your City AZ 12345", ir_with(lines))
    assert m.match_type == "fuzzy" and m.bbox == (50, 80, 160, 120)  # only the address lines are highlighted


def test_not_found_and_short_quotes():
    ir = ir_with(HEADER + ROW)
    assert locate("Totally invented supplier name", ir).match_type == "not_found"
    assert locate("", ir).match_type == "not_found" and locate(None, ir).match_type == "not_found"
    assert locate("zz9", ir).match_type == "not_found"  # too short for fuzzy matching
