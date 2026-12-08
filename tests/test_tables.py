"""Tables in Word and PDF become Markdown rows with a repeated header (decision 0010, lesson 07).

The files are small and built here, with the same writers as `lab.datagen.tables_demo`.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document as DocxFile

from lab.datagen.tables_demo import AFTER, BEFORE, HEADER, TITLE, write_docx, write_pdf
from lab.rag import show
from lab.rag.chunk import chunk_by_structure
from lab.rag.crack import _docx, _docx_paragraphs_only, _pdf, _pdf_plain, crack_units, join, load_file

ROWS = [(f"Company {i}", "fintech", "Seed", str(2010 + i), f"{i}.5", "Mara Lindqvist") for i in range(1, 9)]
HEAD_MD = "| Company | Sector | Round | Year | Amount (USD m) | Lead partner |\n|---|---|---|---|---|---|"


def md(row) -> str:
    return "| " + " | ".join(row) + " |"


def test_word_table_is_lost_by_paragraphs_and_kept_in_order(tmp_path):
    path = tmp_path / "memo.docx"
    write_docx(path, ROWS)
    before = join(_docx_paragraphs_only(path))
    assert "Company 1" not in before and AFTER in before  # the table is silently lost; the text is not
    units = crack_units(path)
    texts = [u.text for u in units]
    assert texts[0] == "\n".join([TITLE, *BEFORE])  # title and the two paragraphs come first
    assert units[1].repeat and texts[1] == HEAD_MD
    assert texts[2:-1] == [md(r) for r in ROWS]  # one unit per row, in order
    assert texts[-1] == AFTER and not units[-1].repeat  # the paragraph after the table, once, at the end


def test_word_table_under_a_heading_keeps_the_section(tmp_path):
    d = DocxFile()
    d.add_heading("Memo", level=1)
    d.add_heading("2. Deals", level=2)
    t = d.add_table(rows=2, cols=2)
    for cell, text in zip(t.rows[0].cells + t.rows[1].cells, ["Deal", "USD m", "d01", "7 | 8"]):
        cell.text = text
    d.add_paragraph("After the table.")
    path = tmp_path / "small.docx"
    d.save(path)
    units = crack_units(path)
    assert [u.section for u in units] == ["", "2. Deals", "2. Deals", "2. Deals", "2. Deals"]
    assert units[3].text == "| d01 | 7 \\| 8 |"  # a '|' inside a cell is escaped
    assert units[4].text == "After the table."


def test_header_stands_above_the_rows_of_every_structure_chunk(tmp_path, word_tokenizer):
    path = tmp_path / "memo.docx"
    write_docx(path, ROWS)
    chunks = chunk_by_structure(load_file(path), word_tokenizer, size=80, overlap=0)
    assert len(chunks) >= 3
    assert chunks[0].text.startswith(TITLE)  # the text before the table gets no header on top
    rows_seen = []
    for c in chunks:
        lines = c.text.split("\n")
        rows = [n for n, line in enumerate(lines) if line.startswith("| Company ") and "Sector" not in line]
        if rows:
            assert "\n".join(lines[rows[0] - 2:rows[0]]) == HEAD_MD, c.text  # header right above row 1
        rows_seen += [lines[n] for n in rows]
    assert rows_seen == [md(r) for r in ROWS]  # every row once, none cut


def test_pdf_ruled_table_becomes_markdown_rows(tmp_path):
    path = tmp_path / "memo.pdf"
    write_pdf(path, ROWS)
    plain = join(_pdf_plain(path))
    assert "|" not in plain and "Company 1 fintech Seed 2011 1.5 Mara Lindqvist" in plain  # cells run together
    units = crack_units(path)
    assert units[1].repeat and units[1].text == HEAD_MD
    assert [u.text for u in units[2:-1]] == [md(r) for r in ROWS]


def test_page_break_neither_drops_nor_repeats_a_row(tmp_path):
    rows = [(f"Company {i}", "climate", "Series A", "2024", f"{i}", "Tomas Reyes") for i in range(1, 61)]
    path = tmp_path / "long.pdf"
    write_pdf(path, rows)
    plain = join(_pdf_plain(path))
    assert plain.count("Company Sector Round") >= 2  # the PDF repeats the header on the new page
    units = crack_units(path)
    assert sum(u.repeat for u in units) == 1  # one logical table: the header once
    assert [u.text for u in units if u.text.startswith("| Company ") and not u.repeat] == [md(r) for r in rows]
    text = join(units)
    assert text.count(BEFORE[0].split()[0] + " memo reviews") == 1  # text around the table: once
    assert text.count("Questions about single deals") == 1


def test_corpus_files_crack_exactly_as_before(data_dir):
    """No corpus file has a table in Word or a ruled table in PDF, so the new readers give the old units."""
    for name in ("sharepoint/committee/ic-memo-talvik.docx", "sharepoint/research/climate-outlook-2022.docx"):
        assert _docx(data_dir / name) == _docx_paragraphs_only(data_dir / name), name
    for name in ("sharepoint/policies/travel-policy-2026.pdf", "sharepoint/policies/compliance-manual.pdf"):
        assert _pdf(data_dir / name) == _pdf_plain(data_dir / name), name


def test_show_takes_a_file_outside_the_corpus(tmp_path, capsys):
    path = tmp_path / "memo.docx"
    write_docx(path, ROWS)
    show.crack(show.pick(str(path), tmp_path / "no-corpus", tables=False), lines=40, units=False)
    assert "| Company" not in capsys.readouterr().out
    show.crack(show.pick(str(path), tmp_path / "no-corpus", tables=True), lines=40, units=True)
    assert "(repeat)  | Company | Sector" in capsys.readouterr().out
