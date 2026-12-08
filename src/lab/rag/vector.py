"""Vector search by hand: exhaustive search with cosine similarity.

Exhaustive = compare the question with every vector. The result is exact. The price is time: one
comparison per chunk for every question. HNSW is the fast, approximate way; hnsw_demo.py measures it with faiss.
"""

from __future__ import annotations

import math

import numpy as np

from .allowed import Allowed, as_check
from .chunk import Chunk
from .embed import Embedder


def cosine(a, b) -> float:
    """The angle between two vectors, not their length: 1 = same direction, 0 = nothing in common."""
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    if length_a == 0 or length_b == 0:
        return 0.0
    return dot / (length_a * length_b)


class VectorIndex:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, vectors: np.ndarray | None = None,
                 fast: bool = False):
        """`vectors`: one row per chunk, made earlier by the same model (ingest.py keeps them on disk).
        Without it, the chunks are embedded now.

        `fast`: the same cosine, but numpy compares the question with all vectors at once. For the large
        corpus (decision 0011, tens of thousands of chunks) the loop by hand takes seconds per question.
        The main corpus keeps the loop: the last digits of a float can differ, and the lessons quote its
        output, near ties included."""
        self.embedder = embedder
        self.fast = fast
        self.chunk_ids = [c.chunk_id for c in chunks]
        # One vector per chunk. A new model means all of these must be made again: a full re-index.
        if vectors is None:
            vectors = embedder.embed_documents([c.text for c in chunks]) if chunks else np.zeros((0, 0))
        self.vectors = vectors
        if fast and len(self.chunk_ids):
            rows = np.asarray(vectors, dtype=float)
            self._unit = rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-12)

    def search(self, query: str, k: int = 10, allowed: Allowed = None) -> list[tuple[str, float]]:
        """The k closest chunks as (chunk_id, cosine), closest first.

        `allowed` is a pre-filter (see allowed.py): a forbidden chunk is never compared with the question.
        """
        may_enter = as_check(allowed)
        question = self.embedder.embed_query(query)  # the same model as for the chunks
        if self.fast:
            if not self.chunk_ids:
                return []
            q = np.asarray(question, dtype=float)
            all_scores = self._unit @ (q / max(float(np.linalg.norm(q)), 1e-12))
            scores = [(chunk_id, float(s)) for chunk_id, s in zip(self.chunk_ids, all_scores) if may_enter(chunk_id)]
            return sorted(scores, key=lambda item: (-item[1], item[0]))[:k]
        scores = [(chunk_id, cosine(question, vector))
                  for chunk_id, vector in zip(self.chunk_ids, self.vectors) if may_enter(chunk_id)]
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:k]
