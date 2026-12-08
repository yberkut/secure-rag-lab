"""The cost napkin, lesson 11: the counts behind every line, checked by hand on a tiny corpus."""

from __future__ import annotations

import argparse

from lab.rag.contextualize import CONTEXT_PROMPT
from lab.rag.cost import measure, report
from lab.rag.crack import Document


def doc(doc_id: str, n_words: int) -> Document:
    return Document(doc_id, doc_id, f"x/{doc_id}.pdf", (), (), " ".join(f"w{i}" for i in range(n_words)))


def test_counts_by_hand(word_tokenizer):
    instruction = len(CONTEXT_PROMPT.format(whole_document="", chunk_content="").split())
    docs = [doc("long", 30), doc("short", 5)]
    c = measure(docs, word_tokenizer, "fixed", size=10, overlap=0, cache_min=20)
    assert (c.docs, c.doc_tokens, c.chunks, c.chunk_tokens) == (2, 35, 4, 35)  # 3 chunks + 1 chunk
    # no cache: every call pays the whole document again
    assert c.calls_input == 3 * (30 + instruction) + 30 + (5 + 5 + instruction)
    # cache: the long document is written once and read twice; the short one is too short to cache
    assert (c.cache_writes, c.cache_reads, c.short_docs) == (30, 60, 1)
    assert c.uncached == 30 + 3 * instruction + (5 + instruction + 5)


def test_overlap_makes_more_chunk_tokens_than_document_tokens(word_tokenizer):
    c = measure([doc("d", 100)], word_tokenizer, "fixed", size=40, overlap=10, cache_min=0)
    assert c.chunks == 3 and c.chunk_tokens == 40 + 40 + 40  # windows start at 0, 30, 60


def test_report_prints_formulas_and_scales(word_tokenizer, capsys):
    c = measure([doc("long", 30), doc("short", 5)], word_tokenizer, "fixed", 10, 0, 20)
    args = argparse.Namespace(scale_docs=200, chunker="fixed", chunk_size=10, overlap=0, embed_price_per_mtok=0.02,
                              embed_tokens_per_minute=None, dims=384, index_overhead=1.0, with_context=False,
                              context_tokens=100, llm_input_price_per_mtok=0.10, llm_output_price_per_mtok=0.50,
                              llm_cache_write_price_per_mtok=0.125, llm_cache_read_price_per_mtok=0.01,
                              cache_min_tokens=512)
    report(c, args)
    out = capsys.readouterr().out
    assert "f = 200 / 2 = 100.00" in out and "ASSUMPTION: linear scaling" in out
    assert "chunks           = 4 x f" in out and "= 400" in out
    assert "chunks x dims x 4 x overhead = 400 x 384 x 4 x 1.0 = 0.6 MB" in out  # 400 * 384 * 4 = 614,400 bytes
    assert "limit not set" in out
