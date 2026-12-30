"""Small data classes passed between the layers."""
from dataclasses import dataclass


@dataclass
class SourceFile:
    """One file as listed by a connector (no content yet)."""
    doc_id: str
    name: str
    folder: str        # e.g. "HR" or "HR/Policies"; "" for the top folder
    file_type: str     # "pdf", "gdoc", "docx", "txt" or "unsupported"
    fingerprint: str   # changes when the content changes


@dataclass
class SearchFilters:
    """Limits which documents a question may search."""
    file_name: str | None = None
    folder: str | None = None
    file_type: str | None = None
    include_archived: bool = False
    include_restricted: bool = False   # set by the server, never by the user


@dataclass
class RetrievedChunk:
    """One chunk found by the search."""
    chunk_id: int
    text: str
    doc_id: str
    file_name: str
    folder: str
    archived: bool
