"""RRF, lesson E01 step 4: merge two lists by position."""

from __future__ import annotations

import pytest

from lab.rag.chunk import Chunk
from lab.rag.embed import FakeEmbedder
from lab.rag.rights import NO_FILTER
from lab.rag.rrf import rrf
from lab.rag.search import SearchIndex


def test_lesson_example_a_at_places_1_and_3_wins():
    keyword = ["A", "D"]  # BM25 scores 17.8 and 9.2
    vector = ["C", "B", "A"]  # cosine 0.83, 0.81, 0.80
    merged = rrf([keyword, vector], k=60)
    assert [chunk_id for chunk_id, _ in merged] == ["A", "C", "B", "D"]
    scores = dict(merged)
    assert scores["A"] == pytest.approx(1 / 61 + 1 / 63)  # 0.0164 + 0.0159 = 0.0323
    assert round(scores["A"], 4) == 0.0323
    assert round(scores["C"], 4) == 0.0164  # first in one list only
    assert round(scores["B"], 4) == round(scores["D"], 4) == 0.0161


def test_rrf_does_not_look_at_scores():
    # Only the order goes in. BM25 cannot win by having bigger numbers.
    assert rrf([["A", "B"], ["B", "A"]])[0][1] == rrf([["A", "B"], ["B", "A"]])[1][1]


def test_one_list_keeps_its_order():
    assert [chunk_id for chunk_id, _ in rrf([["x", "y", "z"]])] == ["x", "y", "z"]


def test_hybrid_puts_a_chunk_from_both_lists_first():
    def chunk(chunk_id, text):
        return Chunk(chunk_id=chunk_id, doc_id=chunk_id, title="", group_ids=(), user_ids=(), text=text)

    index = SearchIndex([chunk("a", "acme dividend cut"), chunk("b", "acme office"), chunk("c", "weather report")],
                        FakeEmbedder())
    hits = index.hybrid("acme dividend", NO_FILTER, k=3)
    assert hits[0][0] == "a"
    assert {chunk_id for chunk_id, _ in hits} == {"a", "b", "c"}  # vector search ranks every chunk
