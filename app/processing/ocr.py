"""Reads text from an image. Needed for scanned PDFs."""
import pytesseract

from app.processing.errors import UnreadableFileError


def image_to_text(image) -> str:
    try:
        return pytesseract.image_to_string(image)
    except pytesseract.TesseractNotFoundError as error:
        raise UnreadableFileError(
            "Scanned file needs OCR, but Tesseract is not installed"
        ) from error
