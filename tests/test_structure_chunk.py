"""Structure-aware chunking, lesson 07: cut between natural units, not inside them."""

from __future__ import annotations

from lab.rag.chunk import chunk_all, chunk_by_structure, chunk_document
from lab.rag.crack import Document, Unit, join, load_documents


def make_doc(units: list[Unit], doc_id: str = "doc") -> Document:
    return Document(doc_id=doc_id, title="A title", path="x/doc.docx", group_ids=("partners",), user_ids=(),
                    text=join(units), units=tuple(units))


def words(n: int, tag: str) -> str:
    return " ".join(f"{tag}{i}" for i in range(n))


def test_whole_units_are_packed_until_the_next_does_not_fit(word_tokenizer):
    doc = make_doc([Unit("", words(4, "t")), Unit("A", words(5, "a")), Unit("B", words(5, "b")),
                    Unit("C", words(5, "c"))])
    chunks = chunk_by_structure(doc, word_tokenizer, size=10)
    assert [c.text.split() for c in chunks] == [words(4, "t").split() + words(5, "a").split(),
                                                words(5, "b").split() + words(5, "c").split()]
    assert [c.section for c in chunks] == ["A", "B; C"]  # the headings each chunk sits under


def test_fixed_cuts_the_same_units_in_the_middle(word_tokenizer):
    doc = make_doc([Unit("", words(4, "t")), Unit("A", words(5, "a")), Unit("B", words(5, "b"))])
    first = chunk_document(doc, word_tokenizer, size=10, overlap=0)[0].text.split()
    assert first[-1] == "b0"  # section B starts in one chunk and goes on in the next


def test_a_unit_too_big_is_split_at_its_lines_then_into_windows(word_tokenizer):
    big = "\n".join([words(6, "x"), words(6, "y"), words(25, "z")])  # three lines; the last is too big alone
    chunks = chunk_by_structure(make_doc([Unit("Big", big)]), word_tokenizer, size=10, overlap=2)
    assert all(len(c.text.split()) <= 10 for c in chunks)
    assert chunks[0].text == words(6, "x") and chunks[1].text == words(6, "y")  # lines are not cut
    assert chunks[2].text.split()[-2:] == chunks[3].text.split()[:2]  # windows inside one line overlap
    assert {c.section for c in chunks} == {"Big"}


def test_table_title_and_header_row_are_on_top_of_every_chunk(word_tokenizer):
    rows = [Unit("", f"r{i} | v{i}") for i in range(10)]
    doc = make_doc([Unit("", "Ledger", repeat=True), Unit("", "Deal | Value", repeat=True), *rows])
    chunks = chunk_by_structure(doc, word_tokenizer, size=13)  # 4 tokens of header, room for 3 rows
    assert len(chunks) == 4
    for c in chunks:
        assert c.text.startswith("Ledger\nDeal | Value\nr")
        assert len(c.text.split()) <= 13


def test_without_units_the_lines_are_the_units(word_tokenizer):
    doc = Document("d", "t", "p", (), (), "one two\nthree four\nfive six")
    assert [c.text for c in chunk_by_structure(doc, word_tokenizer, size=4)] == ["one two\nthree four", "five six"]


def test_chunk_all_picks_the_chunker(word_tokenizer):
    docs = [make_doc([Unit("A", words(5, "a")), Unit("B", words(5, "b"))], doc_id=f"d{n}") for n in range(2)]
    assert len(chunk_all(docs, word_tokenizer, "structure", size=6, overlap=0)) == 4
    assert [c.chunk_id for c in chunk_all(docs, word_tokenizer, "fixed", size=6, overlap=0)] == \
        ["d0#0000", "d0#0001", "d1#0000", "d1#0001"]


# --- the real data (the model's tokenizer, no embeddings) ---


def test_real_structure_chunks_fit_and_keep_sections(data_dir, local_model):
    docs = load_documents(data_dir)
    chunks = chunk_all(docs, local_model, "structure", size=510, overlap=128)
    assert all(len(local_model.spans(c.text)) <= local_model.max_tokens for c in chunks)
    memo = [c for c in chunks if c.doc_id == "ic-memo-talvik"]
    margin = next(c for c in memo if "Gross margin was 58 percent" in c.text)
    assert "5. Unit economics" in margin.section and margin.text.startswith("5. Unit economics")
    ledger = [c for c in chunks if c.doc_id == "deal-ledger"]
    assert len(ledger) == 3 and all(c.text.startswith("Varnholt Capital deal ledger\nDeal ID |") for c in ledger)
