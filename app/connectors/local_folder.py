"""Reads files from a folder on this computer. Used to test without Google Drive."""
import hashlib
from pathlib import Path

from app.connectors.base import ConnectorError
from app.models import SourceFile

FILE_TYPES = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}


class LocalFolderConnector:
    source_name = "local"

    def __init__(self, folder: str):
        self.root = Path(folder)

    def list_files(self) -> list[SourceFile]:
        if not self.root.is_dir():
            raise ConnectorError(f"Folder not found: {self.root}")
        files = []
        for path in sorted(self.root.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                relative = path.relative_to(self.root)
                folder = relative.parent.as_posix()
                files.append(SourceFile(
                    doc_id=relative.as_posix(),
                    name=path.name,
                    folder="" if folder == "." else folder,
                    file_type=FILE_TYPES.get(path.suffix.lower(), "unsupported"),
                    fingerprint=hashlib.md5(path.read_bytes()).hexdigest(),
                ))
        return files

    def download(self, file: SourceFile) -> bytes:
        try:
            return (self.root / file.doc_id).read_bytes()
        except OSError as error:
            raise ConnectorError(f"Could not read file: {error}") from error
