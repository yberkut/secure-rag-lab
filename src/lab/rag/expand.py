"""Small chunk to search, bigger context to answer (lesson 07).

A small chunk gives a sharp vector: it is about one thing. But the answer may need the sentences around
it. So: search with small chunks, then add N neighbour chunks of the same document on each side of every
hit, and give that bigger text to the LLM. search.py does not change; this works on its results.

Works best with the structure chunker: its chunks do not overlap. With fixed chunks and overlap, the
overlap text appears twice in the joined text.
"""

from __future__ import annotations

from dataclasses import dataclass

from .chunk import Chunk


@dataclass(frozen=True)
class Expanded:
    chunk_id: str  # the hit
    score: float
    chunk_ids: tuple[str, ...]  # the hit and its neighbours, in document order
    text: str


def expand(hits: list[tuple[str, float]], chunks: list[Chunk], n: int = 1) -> list[Expanded]:
    """For each hit, add up to n chunks before and n after it, from the same document.
    A hit that is already inside the window of a better hit is dropped: the LLM would read it twice."""
    by_doc: dict[str, list[Chunk]] = {}
    for c in chunks:  # chunks of one document are in order: #0000, #0001, ...
        by_doc.setdefault(c.doc_id, []).append(c)
    place = {c.chunk_id: (c.doc_id, i) for doc_chunks in by_doc.values() for i, c in enumerate(doc_chunks)}

    out, seen = [], set()
    for chunk_id, score in hits:
        if chunk_id in seen:
            continue
        doc_id, i = place[chunk_id]
        window = by_doc[doc_id][max(0, i - n):i + n + 1]
        seen.update(c.chunk_id for c in window)
        out.append(Expanded(chunk_id, score, tuple(c.chunk_id for c in window), "\n".join(c.text for c in window)))
    return out
