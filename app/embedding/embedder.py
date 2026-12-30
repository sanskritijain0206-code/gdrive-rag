"""Turns text into vectors (lists of numbers that represent meaning)."""
import hashlib
import re
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return one vector of length 1 (normalized) per text."""


class SentenceTransformerEmbedder:
    """The real model. Texts with similar meaning get similar vectors."""

    def __init__(self, model_name: str):
        self.name = model_name
        self._model = None

    def embed(self, texts: list[str]) -> np.ndarray:
        if self._model is None:   # load only when first needed, because it is slow
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.name)
        vectors = self._model.encode(texts, batch_size=32, normalize_embeddings=True)
        return np.asarray(vectors, dtype="float32")


class HashingEmbedder:
    """A simple stand-in for offline tests. It matches words, not meaning."""

    name = "hashing-512"

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), 512), dtype="float32")
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                position = int(hashlib.md5(word.encode()).hexdigest(), 16) % 512
                vectors[row, position] += 1
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.maximum(lengths, 1e-9)
