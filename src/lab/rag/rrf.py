"""RRF (Reciprocal Rank Fusion): merge ranked lists by position, not by score.

BM25 scores have no upper limit; cosine lives in a narrow range. The two scales cannot be added.
A position in a list can always be compared. So:

    RRF score of a chunk = sum over the lists of 1 / (k + position in that list)
"""

from __future__ import annotations

from collections import defaultdict

RRF_K = 60  # a small constant: it softens the gap between place 1 and place 2


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Each ranking is a list of chunk ids, best first. Returns (chunk_id, rrf score), best first."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] += 1 / (k + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
