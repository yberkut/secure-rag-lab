"""One place that holds both indexes and gives three searches: keyword, vector, hybrid.

Every search takes an optional `allowed` (see allowed.py). It is a PRE-filter: the permission check runs
inside the search, before the ranking. access.py makes `allowed` from the user's groups.
"""

from __future__ import annotations

import numpy as np

from .allowed import Allowed
from .bm25 import BM25Index
from .chunk import Chunk
from .embed import Embedder
from .rrf import rrf
from .vector import VectorIndex

DEPTH = 50  # how many results each search gives to RRF


class SearchIndex:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, vectors: np.ndarray | None = None,
                 fast: bool = False):
        """`vectors`: stored vectors of the chunks, one row each (ingest.py). None: embed the chunks now.
        `fast`: numpy cosine for the large corpus (vector.py)."""
        self.chunks = {c.chunk_id: c for c in chunks}
        # Two indexes over the same chunks. We must keep them in sync ourselves.
        self.bm25 = BM25Index(chunks)
        self.vectors = VectorIndex(chunks, embedder, vectors, fast)

    def keyword(self, query: str, k: int = 10, allowed: Allowed = None) -> list[tuple[str, float]]:
        return self.bm25.search(query, k, allowed)

    def vector(self, query: str, k: int = 10, allowed: Allowed = None) -> list[tuple[str, float]]:
        return self.vectors.search(query, k, allowed)

    def hybrid(self, query: str, k: int = 10, allowed: Allowed = None) -> list[tuple[str, float]]:
        # SIMPLIFICATION: the two searches run one after the other. A real service runs them at the
        # same time. The result is the same; only the waiting time differs.
        # The filter goes into BOTH searches: RRF then merges two lists that hold only allowed chunks.
        by_keyword = [chunk_id for chunk_id, _ in self.bm25.search(query, DEPTH, allowed)]
        by_vector = [chunk_id for chunk_id, _ in self.vectors.search(query, DEPTH, allowed)]
        return rrf([by_keyword, by_vector])[:k]
