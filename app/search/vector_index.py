"""FAISS index: finds the chunks whose meaning is closest to the question."""
import faiss
import numpy as np


class VectorIndex:
    def __init__(self):
        self._index = None
        self.version = 0   # goes up on every rebuild; the answer cache uses it

    def rebuild(self, chunk_ids: list[int], vectors: np.ndarray | None) -> None:
        """Build a fresh index, then swap it in, so searches never see half of one."""
        new_index = None
        if chunk_ids:
            # Vectors have length 1, so inner product equals cosine similarity.
            new_index = faiss.IndexIDMap2(faiss.IndexFlatIP(vectors.shape[1]))
            new_index.add_with_ids(vectors, np.array(chunk_ids, dtype="int64"))
        self._index = new_index
        self.version += 1

    def search(self, vector: np.ndarray, allowed_ids: list[int], limit: int) -> list[tuple[int, float]]:
        """Return (chunk_id, similarity) pairs, best first."""
        index = self._index
        if index is None or not allowed_ids:
            return []
        only_allowed = faiss.SearchParameters(
            sel=faiss.IDSelectorBatch(np.array(allowed_ids, dtype="int64")))
        scores, ids = index.search(vector.reshape(1, -1), limit, params=only_allowed)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i != -1]
