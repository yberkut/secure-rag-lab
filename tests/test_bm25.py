"""Keyword search, lesson E01 step 1: the inverted index and the three ideas of BM25."""

from __future__ import annotations

import pytest

from lab.rag.bm25 import BM25Index, terms
from lab.rag.chunk import Chunk


def chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(chunk_id=chunk_id, doc_id=chunk_id, title="", group_ids=(), user_ids=(), text=text)


def score(index: BM25Index, query: str, chunk_id: str) -> float:
    return dict(index.search(query, k=100)).get(chunk_id, 0.0)


def test_terms_are_lower_case_words():
    assert terms("ACME cut the Dividend, by 7.5%!") == ["acme", "cut", "the", "dividend", "by", "7", "5"]


def test_inverted_index_maps_a_word_to_its_chunks():
    index = BM25Index([chunk("a", "dividend cut dividend"), chunk("b", "the cut"), chunk("c", "the report")])
    assert index.postings["dividend"] == {0: 2}  # chunk number 0, two times
    assert index.postings["cut"] == {0: 1, 1: 1}
    assert index.lengths == [3, 2, 2]


def test_idea_1_a_rare_word_weighs_more():
    chunks = [chunk(f"c{i}", "the report") for i in range(9)] + [chunk("a", "the acme report")]
    index = BM25Index(chunks)
    assert index.idf("acme") > 10 * index.idf("the")  # "the" is in every chunk: almost no weight
    assert index.search("the acme", k=1)[0][0] == "a"


def test_idea_2_a_repeat_helps_but_with_saturation():
    filler = " x" * 20  # the same length for all, so only the repeats differ
    chunks = [chunk(f"t{n}", "dividend " * n + "y " * (10 - n) + filler) for n in range(0, 11)]
    index = BM25Index(chunks, b=0)
    s = [score(index, "dividend", f"t{n}") for n in range(0, 11)]
    assert s[0] == 0  # the word is not there: no score at all
    assert s[1] - s[0] > 5 * (s[10] - s[9])  # the first time is worth much more than the tenth
    assert s == sorted(s) and s[10] < index.idf("dividend")  # it grows, but it never passes idf


def test_idea_3_a_long_chunk_pays_a_little():
    index = BM25Index([chunk("note", "dividend" + " x" * 99), chunk("report", "dividend" + " x" * 9_999)])
    assert score(index, "dividend", "note") > score(index, "dividend", "report") > 0


def test_price_no_synonyms():
    index = BM25Index([chunk("a", "the board cut the dividend")])
    assert index.search("payout") == []  # "payout" does not find "dividend"


def test_scores_have_no_fixed_scale():
    index = BM25Index([chunk("a", "acme dividend cut"), chunk("b", "the report"), chunk("c", "the plan")])
    one_word = index.search("acme")[0][1]
    three_words = index.search("acme dividend cut")[0][1]
    assert three_words == pytest.approx(3 * one_word)  # more query words, bigger score: no upper limit


def test_best_first_and_only_k(data_dir, local_model):
    from lab.rag.chunk import chunk_document
    from lab.rag.crack import load_documents

    chunks = [c for d in load_documents(data_dir) for c in chunk_document(d, local_model)]
    hits = BM25Index(chunks).search("lead partner Rookwell Energy", k=5)
    assert len(hits) == 5
    assert [s for _, s in hits] == sorted((s for _, s in hits), reverse=True)
    assert hits[0][0].startswith("memo-d04#")  # golden N01: the Rookwell Energy memo
