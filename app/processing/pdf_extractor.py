"""Takes text, headings and tables out of a PDF."""
import io
import re
from collections import Counter

import pdfplumber

from app.processing.errors import UnreadableFileError
from app.processing.ocr import image_to_text
from app.processing.tables import table_to_lines

HEADING, BODY, TABLE, OCR = "heading", "body", "table", "ocr"


def extract_pdf(content: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            body_size = _most_common_font_size(pdf)
            pages = [_read_page(page, body_size) for page in pdf.pages]
    except UnreadableFileError:
        raise
    except Exception as error:
        reason = "password protected" if "Password" in repr(error) else "corrupt or invalid"
        raise UnreadableFileError(f"PDF is {reason}") from error
    return _join_lines(_remove_repeated_edges(pages))


def _most_common_font_size(pdf) -> float:
    sizes = Counter(round(char["size"], 1) for page in pdf.pages for char in page.chars)
    return sizes.most_common(1)[0][0] if sizes else 0


def _read_page(page, body_size: float) -> list[tuple[str, str]]:
    """Return the page as (kind, text) pairs, from top to bottom."""
    if len(page.chars) < 20 and page.images:
        text = image_to_text(page.to_image(resolution=200).original)
        return [(OCR, line.strip()) for line in text.splitlines() if line.strip()]

    tables = page.find_tables()
    items = [(table.bbox[1], TABLE, "\n".join(table_to_lines(table.extract())))
             for table in tables]

    # Read normal text from outside the tables, so nothing is read twice.
    outside = page.filter(lambda obj: not any(_is_inside(obj, t.bbox) for t in tables))
    for line in outside.extract_text_lines():
        size = max(char["size"] for char in line["chars"])
        kind = HEADING if size > body_size * 1.1 else BODY
        items.append((line["top"], kind, line["text"].strip()))

    items.sort(key=lambda item: item[0])
    return [(kind, text) for _, kind, text in items]


def _is_inside(obj: dict, box: tuple) -> bool:
    if "x0" not in obj or "top" not in obj:
        return False
    middle_x = (obj["x0"] + obj["x1"]) / 2
    middle_y = (obj["top"] + obj["bottom"]) / 2
    return box[0] <= middle_x <= box[2] and box[1] <= middle_y <= box[3]


def _remove_repeated_edges(pages: list[list]) -> list[tuple[str, str]]:
    """Drop headers and footers: first or last lines that repeat on every page."""
    def same_line(item):   # "Page 1" and "Page 2" count as the same line
        return re.sub(r"\d+", "#", item[1])

    pages = [page for page in pages if page]
    if len(pages) > 1:
        for edge in (0, -1):
            if len({same_line(page[edge]) for page in pages}) == 1:
                pages = [page[1:] if edge == 0 else page[:-1] for page in pages]
                pages = [page for page in pages if page]
                if not pages:
                    break
    return [item for page in pages for item in page]


def _join_lines(items: list[tuple[str, str]]) -> str:
    """Headings get '## '. Body lines that were cut in the middle are joined again."""
    lines: list[str] = []
    previous_kind = None
    for kind, text in items:
        if kind == HEADING:
            lines.append(f"## {text}")
        elif kind == BODY and previous_kind == BODY and not lines[-1].endswith((".", ":", "!", "?")):
            lines[-1] += f" {text}"
        else:
            lines.append(text)
        previous_kind = kind
    return "\n".join(lines)
