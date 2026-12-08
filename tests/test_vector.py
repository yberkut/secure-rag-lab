"""Vector search, lesson E01 steps 2 and 3: cosine and exhaustive search."""

from __future__ import annotations

import numpy as np
import pytest

from lab.rag.chunk import Chunk
from lab.rag.embed import FakeEmbedder
from lab.rag.vector import VectorIndex, cosine


def chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(chunk_id=chunk_id, doc_id=chunk_id, title="", group_ids=(), user_ids=(), text=text)


def test_lesson_example_cosine():
    assert cosine((1, 0), (0.9, 0.1)) == pytest.approx(0.99, abs=0.005)  # almost the same direction
    assert cosine((1, 0), (0, 1)) == 0  # a right angle: nothing in common


def test_cosine_looks_at_the_angle_not_the_length():
    assert cosine((1, 2), (10, 20)) == pytest.approx(1.0)


def test_exhaustive_search_scores_every_chunk_and_sorts():
    chunks = [chunk("a", "dividend cut"), chunk("b", "office move"), chunk("c", "dividend cut announced")]
    index = VectorIndex(chunks, FakeEmbedder())
    hits = index.search("dividend cut", k=3)
    assert [chunk_id for chunk_id, _ in hits] == ["a", "c", "b"]
    assert hits[0][1] == pytest.approx(1.0) and hits[2][1] == 0
    assert len(index.search("dividend cut", k=2)) == 2


def test_fake_embedder_is_deterministic():
    one, two = FakeEmbedder(), FakeEmbedder()
    assert np.array_equal(one.embed_query("the dividend"), two.embed_query("the dividend"))
    assert one.embed_documents(["a b", "c"]).shape == (2, 64)


# --- the real model ---


def test_real_model_gives_384_numbers(local_model):
    assert local_model.embed_query("hello").shape == (384,)
    assert local_model.embed_documents(["one", "two"]).shape == (2, 384)


def test_real_model_finds_meaning_without_the_same_word(local_model):
    chunks = [chunk("dividend", "The board cut the dividend by half."),
              chunk("office", "The office moves to a new building in March.")]
    hits = VectorIndex(chunks, local_model).search("Did they reduce the payout?", k=2)
    assert hits[0][0] == "dividend"  # no shared word "payout", but the meaning is close
    assert hits[0][1] > hits[1][1]

