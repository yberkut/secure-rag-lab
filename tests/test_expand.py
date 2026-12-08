"""Small chunk to search, bigger context to answer (lesson 07): add the neighbours of each hit."""

from __future__ import annotations

from lab.rag.chunk import Chunk
from lab.rag.expand import expand


def chunks_of(doc_id: str, n: int) -> list[Chunk]:
    return [Chunk(f"{doc_id}#{i:04d}", doc_id, doc_id, (), (), f"{doc_id}-{i}") for i in range(n)]


CHUNKS = chunks_of("a", 5) + chunks_of("b", 2)


def test_one_neighbour_on_each_side():
    [e] = expand([("a#0002", 0.9)], CHUNKS, n=1)
    assert e.chunk_ids == ("a#0001", "a#0002", "a#0003")
    assert e.text == "a-1\na-2\na-3" and e.score == 0.9


def test_never_crosses_into_another_document():
    [e] = expand([("b#0000", 0.5)], CHUNKS, n=2)
    assert e.chunk_ids == ("b#0000", "b#0001")  # no chunk of "a", and nothing before the first chunk


def test_a_hit_inside_a_better_hit_window_is_dropped():
    out = expand([("a#0002", 0.9), ("a#0003", 0.8), ("b#0001", 0.7)], CHUNKS, n=1)
    assert [e.chunk_id for e in out] == ["a#0002", "b#0001"]  # a#0003 is already in the first window


def test_zero_neighbours_is_the_hit_alone():
    assert [e.text for e in expand([("a#0004", 1.0)], CHUNKS, n=0)] == ["a-4"]
