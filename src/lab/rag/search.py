"""One place that holds both indexes and gives three searches: keyword, vector, hybrid.

Every search takes the user, `who`, and there is no default (decision 0018): a caller that forgets the rights gets
an error, not a leak. The index itself finds the chunks this user may see and gives them to the two searches as a
PRE-filter (allowed.py): the check runs before the ranking. rights.NO_FILTER is the one, loud way around it.
"""

from __future__ import annotations

import numpy as np

from .bm25 import BM25Index
from .chunk import Chunk
from .embed import Embedder
from .rights import NO_FILTER, Reader, User, can_see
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

        self._visible: dict[User, frozenset[str]] = {}

    def visible_to(self, who: Reader) -> frozenset[str] | None:
        """The ids of every chunk `who` may see; None means no filter, and only NO_FILTER gives it. Found once per
        user: the chunks of an index never change, new rights make a new index (ingest.py)."""
        if who is NO_FILTER:
            return None
        if not isinstance(who, User):
            raise TypeError(f"a search needs a User (rights.user), got {who!r}")
        if who not in self._visible:
            self._visible[who] = frozenset(cid for cid, chunk in self.chunks.items() if can_see(chunk, who))
        return self._visible[who]

    def keyword(self, query: str, who: Reader, k: int = 10) -> list[tuple[str, float]]:
        return self.bm25.search(query, k, self.visible_to(who))

    def vector(self, query: str, who: Reader, k: int = 10) -> list[tuple[str, float]]:
        return self.vectors.search(query, k, self.visible_to(who))

    def hybrid(self, query: str, who: Reader, k: int = 10) -> list[tuple[str, float]]:
        # SIMPLIFICATION: the two searches run one after the other. A real service runs them at the
        # same time. The result is the same; only the waiting time differs.
        # The filter goes into BOTH searches: RRF then merges two lists that hold only allowed chunks.
        by_keyword = [chunk_id for chunk_id, _ in self.keyword(query, who, DEPTH)]
        by_vector = [chunk_id for chunk_id, _ in self.vector(query, who, DEPTH)]
        return rrf([by_keyword, by_vector])[:k]

    def relevant(self, query: str, who: Reader, k: int = 10,
                 min_keyword_score: float | None = MIN_KEYWORD_SCORE) -> list[str]:
        """Hybrid top k chunk ids, or NOTHING when even the best keyword match is weak ("nothing relevant").
        The answer pipeline and the agent's search tool both use it, so both refuse the same questions.
        `min_keyword_score` None: no keyword gate, the model reads the top k of every question (the Answer
        measure switches it off to see what the model does without it)."""
        if min_keyword_score is not None:
            best = self.keyword(query, who, 1)
            if not best or best[0][1] < min_keyword_score:
                return []
        return [chunk_id for chunk_id, _ in self.hybrid(query, who, k)]
