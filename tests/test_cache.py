"""The vector cache: the same model and the same text give the same vector, so embed it once."""

from __future__ import annotations

import numpy as np

from lab.rag.cache import CachedEmbedder
from lab.rag.embed import FakeEmbedder


class CountingEmbedder(FakeEmbedder):
    """TEST FAKE: a FakeEmbedder that counts how many texts it was asked to embed."""

    def __init__(self):
        super().__init__()
        self.seen = 0

    def embed_documents(self, texts):
        self.seen += len(texts)
        return super().embed_documents(texts)


def test_second_run_reads_from_the_file(tmp_path):
    first = CachedEmbedder(CountingEmbedder(), "fake/model", tmp_path)
    vectors = first.embed_documents(["a b", "c d", "a b"])
    assert first.misses == 2  # "a b" twice is embedded once
    assert (tmp_path / "fake--model.npz").exists()

    model = CountingEmbedder()
    second = CachedEmbedder(model, "fake/model", tmp_path)  # a new run: a new object, the same file
    assert np.array_equal(second.embed_documents(["a b", "c d", "a b"]), vectors)
    assert model.seen == 0 and second.misses == 0


def test_query_and_passage_are_kept_apart(tmp_path):
    cache = CachedEmbedder(CountingEmbedder(), "fake", tmp_path)
    cache.embed_documents(["dividend"])
    cache.embed_query("dividend")
    assert cache.misses == 2  # a real model may embed a question differently from a document


def test_another_model_gets_another_file(tmp_path):
    CachedEmbedder(CountingEmbedder(), "model-one", tmp_path).embed_documents(["x"])
    other = CachedEmbedder(CountingEmbedder(), "model-two", tmp_path)
    other.embed_documents(["x"])
    assert other.misses == 1
