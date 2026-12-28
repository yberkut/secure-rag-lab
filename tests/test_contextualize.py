"""Context across chunks, lesson 06: the index sees context + chunk; the user sees the chunk."""

from __future__ import annotations

from dataclasses import replace

from lab.rag.bm25 import BM25Index
from lab.rag.chunk import Chunk
from lab.rag.contextualize import (
    CONTEXT_PROMPT,
    FakeContextualizer,
    PrefixContextualizer,
    contextualize,
    first_sentence,
)
from lab.rag.crack import Document
from lab.rag.embed import FakeEmbedder
from lab.rag.pipeline import IndexConfig, build
from lab.rag.rights import NO_FILTER

MEMO = Document("memo-t", "Memo: Talvik Robotics", "sharepoint/committee/memo-t.docx", ("partners",), (),
                "Memo: Talvik Robotics\n1. Summary\nWe propose to lead the round.\n5. Unit economics\n"
                "Gross margin was 58 percent last year.")
MIDDLE = Chunk("memo-t#0001", "memo-t", MEMO.title, ("partners",), (), "Gross margin was 58 percent last year.",
               section="5. Unit economics")


def test_prefix_is_title_source_and_section():
    assert PrefixContextualizer().context(MEMO, MIDDLE) == (
        "Document: Memo: Talvik Robotics\nSource: sharepoint/committee\nSection: 5. Unit economics")


def test_index_copy_gets_the_context_the_original_does_not():
    [indexed] = contextualize([MIDDLE], {MEMO.doc_id: MEMO}, PrefixContextualizer())
    assert indexed.chunk_id == MIDDLE.chunk_id  # same id: search results map back to the original
    assert indexed.text.startswith("Document: Memo: Talvik Robotics") and indexed.text.endswith(MIDDLE.text)
    assert MIDDLE.text == "Gross margin was 58 percent last year."  # the original is unchanged


def test_the_prompt_has_the_whole_document_and_the_chunk():
    prompt = CONTEXT_PROMPT.format(whole_document=MEMO.text, chunk_content=MIDDLE.text)
    assert f"<document>\n{MEMO.text}\n</document>" in prompt
    assert f"<chunk>\n{MIDDLE.text}\n</chunk>" in prompt
    assert prompt.endswith("Answer only with the succinct context and nothing else.")


def test_fake_llm_is_deterministic_and_counts_tokens(word_tokenizer):
    fake = FakeContextualizer(word_tokenizer)
    answer = fake.context(MEMO, MIDDLE)
    assert answer == "From Memo: Talvik Robotics. We propose to lead the round."
    assert fake.context(MEMO, MIDDLE) == answer
    prompt = CONTEXT_PROMPT.format(whole_document=MEMO.text, chunk_content=MIDDLE.text)
    assert fake.calls[0].input_tokens == len(prompt.split())  # the whole document is paid for on every call
    assert fake.calls[0].output_tokens == len(answer.split())
    assert len(fake.calls) == 2


def test_first_sentence_skips_the_title_and_headings():
    assert first_sentence("Title\nHeading\nThe first full line.\nMore.") == "The first full line."
    assert first_sentence("Title only") == ""


def test_with_context_the_right_memo_wins():
    """Two memos with the same sentence. Without context, keyword search cannot tell them apart."""
    other = Document("memo-b", "Memo: Brisen Analytics", "sharepoint/committee/memo-b.docx", (), (), "")
    twin = replace(MIDDLE, chunk_id="memo-b#0001", doc_id="memo-b", title=other.title)
    docs = {MEMO.doc_id: MEMO, other.doc_id: other}
    question = "Talvik Robotics gross margin"
    plain = BM25Index([MIDDLE, twin]).search(question, 2)
    assert plain[0][1] == plain[1][1]  # a tie: the chunk text does not name the company
    ranked = BM25Index(contextualize([MIDDLE, twin], docs, PrefixContextualizer())).search(question, 2)
    assert ranked[0][0] == "memo-t#0001" and ranked[0][1] > ranked[1][1]


def test_pipeline_indexes_with_context_and_shows_the_original(word_tokenizer):
    pipe = build([MEMO], word_tokenizer, FakeEmbedder(), IndexConfig("structure", 100, 0, "prefix"))
    [chunk_id] = pipe.chunks
    assert pipe.chunks[chunk_id].text == MEMO.text  # what the user and the LLM see
    assert pipe.index.chunks[chunk_id].text == MEMO.text
    assert pipe.index.keyword("Document", NO_FILTER, 1)[0][0] == chunk_id  # a word of the context: what search sees
