"""Hybrid search: combines meaning search (FAISS) with word search (BM25)."""
from collections import defaultdict

from app.embedding.embedder import Embedder
from app.models import RetrievedChunk, SearchFilters
from app.search.database import Database
from app.search.vector_index import VectorIndex

CANDIDATES = 20       # how many results to take from each search
RANK_CONSTANT = 60    # usual value for Reciprocal Rank Fusion


class Retriever:
    def __init__(self, database: Database, index: VectorIndex, embedder: Embedder,
                 min_similarity: float):
        self.database = database
        self.index = index
        self.embedder = embedder
        self.min_similarity = min_similarity

    def search(self, question: str, filters: SearchFilters, top_k: int) -> list[RetrievedChunk]:
        allowed_ids = self.database.get_allowed_chunk_ids(filters)
        if not allowed_ids:
            return []

        question_vector = self.embedder.embed([question])[0]
        by_meaning = [
            chunk_id
            for chunk_id, score in self.index.search(question_vector, allowed_ids, CANDIDATES)
            if score >= self.min_similarity
        ]
        by_words = self.database.keyword_search(question, allowed_ids, CANDIDATES)

        best_ids = combine_rankings([by_meaning, by_words])
        if not best_ids:
            return []
        return remove_duplicates(self.database.get_chunks(best_ids))[:top_k]


def combine_rankings(rankings: list[list[int]]) -> list[int]:
    """Reciprocal Rank Fusion: a chunk near the top of both lists wins.

    The two searches use different score scales, so we add up 1/rank, not scores.
    """
    points = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            points[chunk_id] += 1 / (RANK_CONSTANT + rank)
    return sorted(points, key=points.get, reverse=True)


def remove_duplicates(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Keep one chunk per text, and prefer the copy that is not archived."""
    best: dict[str, RetrievedChunk] = {}
    for chunk in chunks:
        kept = best.get(chunk.text)
        if kept is None or (kept.archived and not chunk.archived):
            best[chunk.text] = chunk
    return list(best.values())
