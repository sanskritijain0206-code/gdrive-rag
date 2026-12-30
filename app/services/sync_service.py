"""The sync flow: list files -> find changes -> download -> chunk -> embed -> store."""
import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import PurePath

import numpy as np

from app.connectors.base import Connector, ConnectorError
from app.embedding.embedder import Embedder
from app.models import SourceFile
from app.processing.chunker import chunk_text
from app.processing.document_reader import read_document
from app.processing.errors import UnreadableFileError
from app.search.database import Database
from app.search.vector_index import VectorIndex

logger = logging.getLogger(__name__)


class SyncAlreadyRunning(Exception):
    pass


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    renamed: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unchanged: int = 0
    skipped: list[dict] = field(default_factory=list)    # {"file", "reason"}
    warnings: list[dict] = field(default_factory=list)   # {"file", "reason"}


class SyncService:
    def __init__(self, connector: Connector, database: Database, index: VectorIndex,
                 embedder: Embedder, chunk_max_chars: int, chunk_overlap_chars: int,
                 restricted_folders: set[str], archive_folders: set[str], concurrency: int):
        self.connector = connector
        self.database = database
        self.index = index
        self.embedder = embedder
        self.chunk_max_chars = chunk_max_chars
        self.chunk_overlap_chars = chunk_overlap_chars
        self.restricted_folders = restricted_folders
        self.archive_folders = archive_folders
        self.concurrency = concurrency
        self._lock = asyncio.Lock()
        # If any of these change, the old embeddings no longer fit.
        self.index_settings = f"{embedder.name}|{chunk_max_chars}|{chunk_overlap_chars}"

    def load_index(self) -> None:
        """At startup, build the FAISS index from the embeddings in SQLite."""
        if self.database.get_setting("index_settings") == self.index_settings:
            self.index.rebuild(*self.database.get_all_vectors())
        else:
            logger.warning("No usable index yet. Call POST /sync-drive first.")

    async def sync(self) -> SyncReport:
        if self._lock.locked():
            raise SyncAlreadyRunning()
        async with self._lock:
            files = await asyncio.to_thread(self.connector.list_files)
            known = await asyncio.to_thread(self.database.get_documents)
            report = SyncReport()

            to_download = await asyncio.to_thread(self._apply_quick_changes, files, known, report)
            await self._process_all(to_download, known, report)

            await asyncio.to_thread(self._finish)
            return report

    # ---------- step 1: compare Drive with our database ----------

    def _apply_quick_changes(self, files: list[SourceFile], known: dict,
                             report: SyncReport) -> list[SourceFile]:
        """Handle deleted, renamed and unchanged files. Return files to download."""
        settings_changed = self.database.get_setting("index_settings") != self.index_settings
        supported = [file for file in files if file.file_type != "unsupported"]
        for file in files:
            if file.file_type == "unsupported":
                report.skipped.append({"file": self._public_name(file.name, file.folder),
                                       "reason": "Unsupported file type"})

        for doc_id in known.keys() - {file.doc_id for file in supported}:
            self.database.delete_document(doc_id)
            old = known[doc_id]
            report.deleted.append(self._public_name(old["file_name"], old["folder"]))

        to_download = []
        for file in supported:
            old = known.get(file.doc_id)
            if old is None or old["fingerprint"] != file.fingerprint:
                to_download.append(file)
                continue
            moved = (old["file_name"], old["folder"]) != (file.name, file.folder)
            access_changed = (bool(old["restricted"]), bool(old["archived"])) != (
                self._is_restricted(file.folder), self._is_archived(file.folder))
            if moved or access_changed or settings_changed:
                # Same content, so use the saved text and skip the download.
                self._index_document(file, old["text"])
            if moved:
                report.renamed.append(self._public_name(file.name, file.folder))
            else:
                report.unchanged += 1
        return to_download

    # ---------- step 2: download and read several files at the same time ----------

    async def _process_all(self, files: list[SourceFile], known: dict, report: SyncReport) -> None:
        limit = asyncio.Semaphore(self.concurrency)

        async def fetch(file: SourceFile):
            async with limit:
                try:
                    return file, await asyncio.to_thread(self._download_and_read, file), None
                except (ConnectorError, UnreadableFileError) as error:
                    return file, None, error

        for task in asyncio.as_completed([fetch(file) for file in files]):
            file, result, error = await task
            await asyncio.to_thread(self._save_result, file, result, error, known, report)

    def _download_and_read(self, file: SourceFile) -> tuple[str, int]:
        return read_document(self.connector.download(file), file.file_type)

    def _save_result(self, file: SourceFile, result, error, known: dict, report: SyncReport) -> None:
        name = self._public_name(file.name, file.folder)
        old = known.get(file.doc_id)
        if error:
            # An empty fingerprint never matches, so the next sync tries again.
            # Download failed: keep the old text. Unreadable file: remove it.
            keep_old = isinstance(error, ConnectorError) and old is not None
            self._index_document(file, old["text"] if keep_old else "",
                                 fingerprint="", error=str(error))
            report.skipped.append({"file": name, "reason": str(error)})
            return

        text, removed_lines = result
        self._index_document(file, text)
        (report.updated if old else report.added).append(name)
        if removed_lines:
            report.warnings.append({"file": name,
                                    "reason": f"Removed {removed_lines} suspicious line(s)"})

    # ---------- step 3: chunk, embed and store one document ----------

    def _index_document(self, file: SourceFile, text: str, fingerprint: str | None = None,
                        error: str | None = None) -> None:
        chunks = chunk_text(text, self.chunk_max_chars, self.chunk_overlap_chars) if text else []
        # The title tells the search which document a chunk belongs to.
        title = PurePath(file.name).stem.replace("_", " ")
        search_texts = [f"{title}\n{chunk}" for chunk in chunks]
        vectors = self._embed_with_cache(search_texts)
        self.database.save_document(
            file, self.connector.source_name,
            self._is_archived(file.folder), self._is_restricted(file.folder),
            text, list(zip(chunks, search_texts, vectors)),
            fingerprint=file.fingerprint if fingerprint is None else fingerprint, error=error)

    def _embed_with_cache(self, texts: list[str]) -> list[np.ndarray]:
        """Only send texts to the model that it has not seen before."""
        keys = [hashlib.sha256(f"{self.embedder.name}\n{t}".encode()).hexdigest() for t in texts]
        vectors = {key: self.database.get_cached_embedding(key) for key in keys}
        new = {key: text for key, text in zip(keys, texts) if vectors[key] is None}
        if new:
            created = dict(zip(new, self.embedder.embed(list(new.values()))))
            self.database.cache_embeddings(created)
            vectors.update(created)
        return [vectors[key] for key in keys]

    def _finish(self) -> None:
        self.database.set_setting("index_settings", self.index_settings)
        self.index.rebuild(*self.database.get_all_vectors())

    # ---------- folder rules ----------

    def _is_restricted(self, folder: str) -> bool:
        return any(part.lower() in self.restricted_folders for part in folder.split("/"))

    def _is_archived(self, folder: str) -> bool:
        return any(part.lower() in self.archive_folders for part in folder.split("/"))

    def _public_name(self, name: str, folder: str) -> str:
        """Even the name of a restricted file should not leak in the report."""
        return "(restricted file)" if self._is_restricted(folder) else name
