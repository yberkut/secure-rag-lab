"""One index over the made-up data, shared by the test modules: real chunks, real BM25, fake vectors.

Rights, answers and tools do not depend on the embedding model, so the TEST FAKE embedder is enough here,
and building the index once saves time (cracking and chunking every file is the slow part).
"""

from __future__ import annotations

from functools import cache

from lab.rag.embed import FakeEmbedder
from lab.rag.evaluate import build_index
from lab.rag.search import SearchIndex


@cache
def fake_vector_index(data_dir, local_model) -> SearchIndex:
    return build_index(data_dir, tokenizer=local_model, embedder=FakeEmbedder())
