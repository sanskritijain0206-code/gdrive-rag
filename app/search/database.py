"""SQLite storage for documents, chunks, embeddings and keyword search.

SQLite is the single source of truth. The FAISS index is built from it.
"""
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from app.models import RetrievedChunk, SearchFilters, SourceFile

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    file_name TEXT NOT NULL,
    folder TEXT NOT NULL,
    file_type TEXT NOT NULL,
    source TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    archived INTEGER NOT NULL,
    restricted INTEGER NOT NULL,
    text TEXT NOT NULL,
    error TEXT
);
-- AUTOINCREMENT: the id of a deleted chunk is never used again.
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    chunk_text TEXT NOT NULL,
    embedding BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_document ON chunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_words USING fts5(content, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS embedding_cache (text_hash TEXT PRIMARY KEY, embedding BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

STOP_WORDS = set(
    "a an and any are as at be by can do does for from get has have how i if in is it "
    "many me much my of on or our should tell that the their there this to us was we "
    "what when where which who why will with you your".split()
)


class Database:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")   # questions still work during a sync
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        """Open a connection; save if all went well, undo everything if not."""
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # ---------- documents ----------

    def get_documents(self) -> dict[str, sqlite3.Row]:
        query = """SELECT d.*, (SELECT COUNT(*) FROM chunks c WHERE c.doc_id = d.doc_id)
                   AS chunk_count FROM documents d ORDER BY folder, file_name"""
        with self._connect() as db:
            return {row["doc_id"]: row for row in db.execute(query)}

    def save_document(self, file: SourceFile, source: str, archived: bool, restricted: bool,
                      text: str, chunks: list[tuple[str, str, np.ndarray]],
                      fingerprint: str, error: str | None = None) -> None:
        """Replace a document and all its chunks in one step.

        chunks: list of (chunk text, text for keyword search, embedding)
        """
        with self._connect() as db:
            self._delete_chunks(db, file.doc_id)
            db.execute(
                """INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(doc_id) DO UPDATE SET
                     file_name=excluded.file_name, folder=excluded.folder,
                     file_type=excluded.file_type, source=excluded.source,
                     fingerprint=excluded.fingerprint, archived=excluded.archived,
                     restricted=excluded.restricted, text=excluded.text, error=excluded.error""",
                (file.doc_id, file.name, file.folder, file.file_type, source,
                 fingerprint, archived, restricted, text, error),
            )
            for chunk_text, search_text, vector in chunks:
                cursor = db.execute(
                    "INSERT INTO chunks (doc_id, chunk_text, embedding) VALUES (?,?,?)",
                    (file.doc_id, chunk_text, vector.tobytes()),
                )
                db.execute("INSERT INTO chunk_words (rowid, content) VALUES (?,?)",
                           (cursor.lastrowid, search_text))

    def delete_document(self, doc_id: str) -> None:
        with self._connect() as db:
            self._delete_chunks(db, doc_id)
            db.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))

    @staticmethod
    def _delete_chunks(db, doc_id: str) -> None:
        db.execute("DELETE FROM chunk_words WHERE rowid IN "
                   "(SELECT chunk_id FROM chunks WHERE doc_id = ?)", (doc_id,))
        db.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))

    # ---------- search ----------

    def get_all_vectors(self) -> tuple[list[int], np.ndarray | None]:
        with self._connect() as db:
            rows = db.execute("SELECT chunk_id, embedding FROM chunks").fetchall()
        if not rows:
            return [], None
        vectors = np.vstack([np.frombuffer(row["embedding"], dtype="float32") for row in rows])
        return [row["chunk_id"] for row in rows], vectors

    def get_allowed_chunk_ids(self, filters: SearchFilters) -> list[int]:
        """Apply access rules and metadata filters BEFORE searching."""
        conditions, values = ["1 = 1"], []
        if not filters.include_restricted:
            conditions.append("d.restricted = 0")
        if not filters.include_archived:
            conditions.append("d.archived = 0")
        if filters.file_name:
            conditions.append("LOWER(d.file_name) = LOWER(?)")
            values.append(filters.file_name)
        if filters.file_type:
            conditions.append("d.file_type = LOWER(?)")
            values.append(filters.file_type)
        if filters.folder:   # the folder itself, or anything inside it
            folder = filters.folder.strip("/").lower()
            conditions.append("(LOWER(d.folder) = ? OR SUBSTR(LOWER(d.folder), 1, ?) = ?)")
            values.extend([folder, len(folder) + 1, folder + "/"])
        query = ("SELECT c.chunk_id FROM chunks c JOIN documents d USING (doc_id) WHERE "
                 + " AND ".join(conditions))
        with self._connect() as db:
            return [row["chunk_id"] for row in db.execute(query, values)]

    def keyword_search(self, question: str, allowed_ids: list[int], limit: int) -> list[int]:
        """Find chunks with the same words, best first (BM25 ranking)."""
        # Keep codes such as SOP-SEC-014 together so they match as one phrase.
        words = re.findall(r"\w+(?:-\w+)*", question.lower())
        words = [word for word in words if word not in STOP_WORDS]
        if not words or not allowed_ids:
            return []
        match = " OR ".join(f'"{word}"' for word in words)
        with self._connect() as db:
            rows = db.execute("SELECT rowid FROM chunk_words WHERE chunk_words MATCH ? "
                              "ORDER BY bm25(chunk_words)", (match,)).fetchall()
        allowed = set(allowed_ids)
        return [row["rowid"] for row in rows if row["rowid"] in allowed][:limit]

    def get_chunks(self, chunk_ids: list[int]) -> list[RetrievedChunk]:
        """Load chunks in the same order as the given ids."""
        marks = ",".join("?" * len(chunk_ids))
        with self._connect() as db:
            rows = db.execute(
                f"""SELECT c.chunk_id, c.chunk_text, d.doc_id, d.file_name, d.folder, d.archived
                    FROM chunks c JOIN documents d USING (doc_id)
                    WHERE c.chunk_id IN ({marks})""", chunk_ids).fetchall()
        found = {row["chunk_id"]: RetrievedChunk(
            row["chunk_id"], row["chunk_text"], row["doc_id"], row["file_name"],
            row["folder"], bool(row["archived"])) for row in rows}
        return [found[chunk_id] for chunk_id in chunk_ids if chunk_id in found]

    # ---------- embedding cache and settings ----------

    def get_cached_embedding(self, text_hash: str) -> np.ndarray | None:
        with self._connect() as db:
            row = db.execute("SELECT embedding FROM embedding_cache WHERE text_hash = ?",
                             (text_hash,)).fetchone()
        return np.frombuffer(row["embedding"], dtype="float32") if row else None

    def cache_embeddings(self, items: dict[str, np.ndarray]) -> None:
        with self._connect() as db:
            db.executemany("INSERT OR REPLACE INTO embedding_cache VALUES (?,?)",
                           [(text_hash, vector.tobytes()) for text_hash, vector in items.items()])

    def get_setting(self, name: str) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
        return row["value"] if row else None

    def set_setting(self, name: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (name, value))
