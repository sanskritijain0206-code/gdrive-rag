"""The shape of every request and response."""
from pydantic import BaseModel, Field


class AskFilters(BaseModel):
    file_name: str | None = None
    folder: str | None = None
    file_type: str | None = None
    include_archived: bool = False


class AskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000,
                       examples=["What are our company policies on compliance?"])
    top_k: int | None = Field(default=None, ge=1, le=20)
    filters: AskFilters = AskFilters()
    include_passages: bool = False


class Passage(BaseModel):
    doc_id: str
    file_name: str
    text: str


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    mode: str
    cached: bool
    passages: list[Passage] | None = None


class FileNote(BaseModel):
    file: str
    reason: str


class SyncResponse(BaseModel):
    added: list[str]
    updated: list[str]
    renamed: list[str]
    deleted: list[str]
    unchanged: int
    skipped: list[FileNote]
    warnings: list[FileNote]


class DocumentInfo(BaseModel):
    doc_id: str
    file_name: str
    folder: str
    file_type: str
    source: str
    archived: bool
    chunks: int
    error: str | None
