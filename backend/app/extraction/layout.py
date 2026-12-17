"""Layout-preserving text: lines on the same visual row are joined, and columns are aligned with
spaces based on x-coordinates. Small models extract far better from this than from plain text."""
from app.processing.ir import DocumentIR, Line, Page

COLUMNS = 110  # characters across a full page width


def group_rows(lines: list[Line]) -> list[list[Line]]:
    """Group lines whose vertical centres are close into one row, each row sorted left to right."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda ln: (ln.bbox[1] + ln.bbox[3]) / 2):
        center = (line.bbox[1] + line.bbox[3]) / 2
        height = max(line.bbox[3] - line.bbox[1], 1)
        if rows:
            last = rows[-1]
            last_center = sum((ln.bbox[1] + ln.bbox[3]) / 2 for ln in last) / len(last)
            if abs(center - last_center) <= max(2.0, height * 0.5):
                last.append(line)
                continue
        rows.append([line])
    return [sorted(row, key=lambda ln: ln.bbox[0]) for row in rows]


def row_text(row: list[Line], page_width: float) -> str:
    out = ""
    for line in row:
        col = int(line.bbox[0] / max(page_width, 1) * COLUMNS)
        if out:
            out += " " * max(2, col - len(out))
        else:
            out = " " * min(col, 8)  # keep a hint of indentation without wasting tokens
        out += line.text
    return out.rstrip()


def page_text(page: Page) -> str:
    return "\n".join(row_text(row, page.width) for row in group_rows(page.lines))


def layout_text(ir: DocumentIR) -> str:
    return "\n".join(f"=== PAGE {p.number} ===\n{page_text(p)}" for p in ir.pages)
