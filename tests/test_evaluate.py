"""The measure for search (rule 3): golden questions, and is the expected document in the top k?

These numbers were measured on 2026-12-04. A change that makes search worse fails here.
Since decision 0018 the search runs as in serving: with the title on every chunk and with the asker's rights. First
places before that: keyword 13, vector 11, hybrid 14.
The 5 long documents (datagen/long_docs.py) were added the same day. The normal numbers stayed. N14
"client dinner" is only at place 5 for vector search, behind "7. Meals while travelling" of the travel
policies: close in meaning.
"""

from __future__ import annotations

import pytest

from lab.rag.cache import CachedEmbedder
from lab.rag.crack import load_documents
from lab.rag.embed import MODEL_NAME
from lab.rag.evaluate import build_index
from lab.rag.golden import MODES, Measure, load_golden, measure
from lab.rag.pipeline import IndexConfig, build
from lab.rag.rights import NO_FILTER

GOLDEN = load_golden()


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return build_index(data_dir, tokenizer=local_model, embedder=local_model)


def hits(index, k: int) -> dict[str, int]:
    result = measure(index, GOLDEN, k, types=("normal",))
    assert len(result.ids("normal")) == 15  # the 15 normal questions
    return {mode: result.hits(mode, "normal") for mode in MODES}


def test_expected_document_is_first(index):
    assert hits(index, k=1) == {"keyword": 14, "vector": 13, "hybrid": 15}


def test_expected_document_is_in_top_5(index):
    assert hits(index, k=5) == {"keyword": 15, "vector": 14, "hybrid": 15}


def test_keyword_wins_on_an_exact_date_and_name(index):
    question = "What did the CEO of Zarvik Route say about net revenue churn on the call of 26 April 2025?"
    assert index.keyword(question, NO_FILTER, 1)[0][0] == "call-2025-04-26-c21#0000"
    assert "call-2025-04-26-c21#0000" not in [chunk_id for chunk_id, _ in index.vector(question, NO_FILTER, 5)]
    assert index.hybrid(question, NO_FILTER, 1)[0][0] == "call-2025-04-26-c21#0000"  # hybrid keeps the keyword hit


# --- long questions: is the CHUNK that holds the answer in the top 5? ---


@pytest.fixture(scope="module")
def docs(data_dir):
    return load_documents(data_dir)


@pytest.fixture(scope="module")
def cached(local_model):
    """The real model behind the vector cache in .cache/vectors: same model + same text = same vector."""
    return CachedEmbedder(local_model, MODEL_NAME)


def long_hits(pipe) -> dict[str, int]:
    result = measure(pipe.index, GOLDEN, 5, types=("long",))
    assert len(result.ids("long")) == 8
    return {mode: result.hits(mode, "long") for mode in MODES}


def test_long_questions_without_context(docs, local_model, cached):
    pipe = build(docs, local_model, cached, IndexConfig(context="none"))
    assert long_hits(pipe) == {"keyword": 6, "vector": 6, "hybrid": 7}


def test_prefix_context_finds_every_long_answer(docs, local_model, cached):
    pipe = build(docs, local_model, cached)  # as served: the title and the folder before each chunk
    assert long_hits(pipe) == {"keyword": 8, "vector": 8, "hybrid": 8}


def test_a_measure_comes_back_from_its_file_as_it_was(index, tmp_path):
    result = measure(index, GOLDEN, 5, types=("normal",))
    result.save(tmp_path / "deep" / "search.json")
    assert Measure.load(tmp_path / "deep" / "search.json") == result
    assert result.hit_rate("keyword", "normal") == 1.0  # 15 of 15 (test_expected_document_is_in_top_5)
