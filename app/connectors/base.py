"""The contract every document source must follow."""
from typing import Protocol

from app.models import SourceFile


class ConnectorError(Exception):
    """The source could not be reached, or a file could not be downloaded."""


class Connector(Protocol):
    source_name: str

    def list_files(self) -> list[SourceFile]:
        """Return every file in the source, including sub-folders."""

    def download(self, file: SourceFile) -> bytes:
        """Return the content of one file."""
