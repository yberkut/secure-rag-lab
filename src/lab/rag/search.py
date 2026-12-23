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
MIN_KEYWORD_SCORE = 4.0  # weaker best keyword match = "nothing relevant". Measured on both
# golden sets with the title on every chunk (decision 0016): the weakest question that search must answer scored
# 5.10 on the main corpus and 6.07 on the large one. On the main corpus 6 of the 10 to refuse score below 4.


class SearchIndex:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, vectors: np.ndarray | None = None,
                 fast: bool = False, indexed: list[Chunk] | None = None):
        """`vectors`: stored vectors of the chunks, one row each (ingest.py). None: embed the chunks now.
        `fast`: numpy cosine for the large corpus (vector.py).
        `indexed`: the same chunks with context in front of the text (contextualize.py). The two searches read
        these; the user and the model get `chunks`, the original text. None: no context."""
        indexed = chunks if indexed is None else indexed
        assert [c.chunk_id for c in indexed] == [c.chunk_id for c in chunks], "the same chunks, in the same order"
        self.chunks = {c.chunk_id: c for c in chunks}
        # Two indexes over the same chunks. We must keep them in sync ourselves.
        self.bm25 = BM25Index(indexed)
        self.vectors = VectorIndex(indexed, embedder, vectors, fast)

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

    def relevant(self, query: str, k: int = 10, allowed: Allowed = None,
                 min_keyword_score: float | None = MIN_KEYWORD_SCORE) -> list[str]:
        """Hybrid top k chunk ids, or NOTHING when even the best keyword match is weak ("nothing relevant").
        The answer pipeline and the agent's search tool both use it, so both refuse the same questions.
        `min_keyword_score` None: no keyword gate, the model reads the top k of every question (the Answer
        measure switches it off to see what the model does without it)."""
        if min_keyword_score is not None:
            best = self.keyword(query, 1, allowed)
            if not best or best[0][1] < min_keyword_score:
                return []
        return [chunk_id for chunk_id, _ in self.hybrid(query, k, allowed)]
