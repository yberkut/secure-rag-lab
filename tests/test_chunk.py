"""Chunking, lesson E02: fixed size, overlap, and the fields on every chunk."""

from __future__ import annotations

from lab.rag.chunk import CHUNK_SIZE, chunk_document
from lab.rag.crack import Document, load_documents


def make_doc(n_words: int) -> Document:
    text = " ".join(f"w{i}" for i in range(n_words))
    return Document(doc_id="memo-x", title="A memo", path="x.docx", group_ids=("partners",), user_ids=("mara",), text=text)


def test_lesson_example_10000_tokens_give_26_chunks(word_tokenizer):
    doc = make_doc(10_000)
    assert len(chunk_document(doc, word_tokenizer, size=512, overlap=128)) == 26
    assert len(chunk_document(doc, word_tokenizer, size=512, overlap=0)) == 20  # overlap costs 30 % more chunks


def test_neighbours_share_the_overlap(word_tokenizer):
    chunks = chunk_document(make_doc(1000), word_tokenizer, size=512, overlap=128)
    first, second = chunks[0].text.split(), chunks[1].text.split()
    assert len(first) == 512
    assert first[-128:] == second[:128]  # the last 128 tokens of chunk 1 open chunk 2
    assert second[0] == "w384"  # step = 512 - 128


def test_nothing_is_lost(word_tokenizer):
    doc = make_doc(1000)
    chunks = chunk_document(doc, word_tokenizer, size=100, overlap=25)
    seen = {w for c in chunks for w in c.text.split()}
    assert seen == set(doc.text.split())


def test_fields_on_every_chunk(word_tokenizer):
    chunks = chunk_document(make_doc(1000), word_tokenizer, size=512, overlap=128)
    assert [c.chunk_id for c in chunks] == ["memo-x#0000", "memo-x#0001", "memo-x#0002"]
    for c in chunks:
        assert (c.doc_id, c.title, c.group_ids, c.user_ids) == ("memo-x", "A memo", ("partners",), ("mara",))


def test_chunk_ids_are_stable(word_tokenizer):
    doc = make_doc(1000)
    assert chunk_document(doc, word_tokenizer) == chunk_document(doc, word_tokenizer)  # a second pass gives the same ids


def test_short_and_empty_documents(word_tokenizer):
    assert len(chunk_document(make_doc(5), word_tokenizer)) == 1
    assert chunk_document(make_doc(0), word_tokenizer) == []


# --- the real model ---


def test_real_tokens_are_not_words(local_model):
    text = "Varnholt Capital proposes to invest USD 7.0 million."
    pieces = [text[a:b] for a, b in local_model.spans(text)]
    assert pieces == ["Var", "nh", "olt", "Capital", "proposes", "to", "invest", "USD", "7", ".", "0", "million", "."]
    assert len(pieces) == 13 and len(text.split()) == 8  # 13 tokens for 8 words


def test_model_limit_is_510_tokens_of_our_text(local_model):
    assert local_model.max_tokens == CHUNK_SIZE == 510  # 512 minus [CLS] and [SEP]


def test_every_real_chunk_fits_the_model(data_dir, local_model):
    docs = load_documents(data_dir)
    chunks = [c for d in docs for c in chunk_document(d, local_model)]
    assert all(len(local_model.spans(c.text)) <= local_model.max_tokens for c in chunks)
    assert len({c.chunk_id for c in chunks}) == len(chunks)  # ids are unique
    ledger = [c for c in chunks if c.doc_id == "deal-ledger"]
    assert len(ledger) > 1  # the long table is cut into several chunks
