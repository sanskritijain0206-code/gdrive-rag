"""Main entry of the processing layer: file bytes in, clean text out."""
from app.processing.cleaner import clean_text
from app.processing.docx_extractor import extract_docx
from app.processing.errors import UnreadableFileError
from app.processing.injection_guard import remove_injections
from app.processing.pdf_extractor import extract_pdf
from app.processing.txt_extractor import extract_txt

EXTRACTORS = {
    "pdf": extract_pdf,
    "docx": extract_docx,
    "gdoc": extract_docx,   # Google Docs are downloaded as .docx
    "txt": extract_txt,
}


def read_document(content: bytes, file_type: str) -> tuple[str, int]:
    """Return (clean text, number of suspicious lines removed)."""
    if not content:
        raise UnreadableFileError("File is empty")
    try:
        text = clean_text(EXTRACTORS[file_type](content))
    except UnreadableFileError:
        raise
    except Exception as error:   # one strange file must not stop the whole sync
        raise UnreadableFileError(f"Could not read file: {error}") from error
    text, removed = remove_injections(text)
    if not text:
        raise UnreadableFileError("No text found in file")
    return text, removed
