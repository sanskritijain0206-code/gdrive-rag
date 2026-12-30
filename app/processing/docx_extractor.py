"""Takes text, headings and tables out of a Word file or an exported Google Doc."""
import io

from docx import Document
from docx.table import Table

from app.processing.errors import UnreadableFileError
from app.processing.tables import table_to_lines


def extract_docx(content: bytes) -> str:
    try:
        document = Document(io.BytesIO(content))
    except Exception as error:
        raise UnreadableFileError("Word document is corrupt or invalid") from error

    lines = []
    for block in document.iter_inner_content():   # paragraphs and tables, in order
        if isinstance(block, Table):
            rows = [[cell.text for cell in row.cells] for row in block.rows]
            lines.extend(table_to_lines(rows))
        elif block.text.strip():
            is_heading = block.style.name.startswith(("Heading", "Title"))
            lines.append(f"## {block.text}" if is_heading else block.text)
    return "\n".join(lines)
