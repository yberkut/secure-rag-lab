"""Cracking: open a file and take the plain text out of it. One small function per format.

The text comes from the real file (docx, pptx, xlsx, pdf, eml, vtt), never from the "text" field of
manifest.jsonl. That field is the truth we test the cracking against (tests/test_crack.py).

Each reader gives a list of units, not one string. A unit is a natural piece of the file: a section under a
heading (docx, pdf), a slide (pptx), a row (xlsx), a speaker turn (vtt), the head or the body of a mail.
The plain text is the units joined by new lines, so nothing is lost. The structure-aware chunker
(chunk.py) uses the units: it cuts between them, not inside them.

Tables (decision 0010). The rule is the same for every format: one unit per data row, and the header row is
marked `repeat`, so it stands on top of every chunk. Only the reading differs:
    xlsx  the cells are there: 'cell | cell | cell'.
    docx  a Word table is in the XML; we read it in document order, as Markdown rows '| a | b |'.
    pdf   a PDF has no tables, only text and lines at positions. pdfplumber rebuilds a table from the DRAWN
          cell borders; then the same Markdown rows. A PDF with no ruled table is read as before (pypdf).
`tables=False` reads as before this change (Word: paragraphs only; PDF: plain text), for the lesson's
"before" view.
"""

from __future__ import annotations

import email
import email.policy
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from docx import Document as DocxFile
from docx.table import Table
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader


@dataclass(frozen=True)
class Unit:
    section: str  # the heading this unit sits under, "" if none is known
    text: str
    repeat: bool = False  # True for a table's title and header row: repeat them on top of every chunk


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    path: str
    group_ids: tuple[str, ...]
    user_ids: tuple[str, ...]
    text: str
    units: tuple[Unit, ...] = ()  # the same text, cut at natural borders; empty if not known


def load_documents(data_dir: Path, tables: bool = True) -> list[Document]:
    """Read every document in the data folder: rights from the manifest, text from the file itself."""
    docs = []
    for line in (data_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        units = crack_units(data_dir / row["path"], tables)
        # SIMPLIFICATION: id, title and rights come from manifest.jsonl.
        # A real connector asks the source system for them (SharePoint, the mail server).
        docs.append(Document(
            doc_id=row["id"],
            title=row["title"],
            path=row["path"],
            group_ids=tuple(row["acl"]["groups"]),
            user_ids=tuple(row["acl"]["users"]),
            text=join(units),
            units=tuple(units),
        ))
    return docs


def load_file(path: Path, tables: bool = True) -> Document:
    """One file outside the corpus (no manifest, no rights): the id is the file name."""
    units = crack_units(path, tables)
    return Document(doc_id=path.stem, title=units[0].text.split("\n")[0] if units else path.name,
                    path=path.as_posix(), group_ids=(), user_ids=(), text=join(units), units=tuple(units))


def crack(path: Path) -> str:
    return join(crack_units(path))


def crack_units(path: Path, tables: bool = True) -> list[Unit]:
    if not tables and path.suffix == ".docx":
        return _docx_paragraphs_only(path)
    if not tables and path.suffix == ".pdf":
        return _pdf_plain(path)
    readers = {".eml": _eml, ".vtt": _vtt, ".docx": _docx, ".pptx": _pptx, ".xlsx": _xlsx, ".pdf": _pdf}
    return readers[path.suffix](path)


def join(units: list[Unit]) -> str:
    return "\n".join(u.text for u in units)


def _eml(path: Path) -> list[Unit]:
    """Two units: the head (subject, from, to, date) and the body."""
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    sent = msg["Date"].datetime.date().isoformat()  # "Fri, 25 Sep 2020 09:00:00 +0000" -> "2020-09-25"
    head = [msg["Subject"], f"From: {msg['From']}", f"To: {msg['To']}", f"Date: {sent}"]
    return [Unit("", "\n".join(head)), Unit("", msg.get_content().strip())]


def _vtt(path: Path) -> list[Unit]:
    """A WebVTT transcript: keep the title note and the spoken lines, drop numbers and time stamps.
    One unit per speaker turn."""
    units = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("NOTE "):
            units.append(Unit("", line.removeprefix("NOTE ")))
        elif spoken := re.fullmatch(r"<v ([^>]+)>(.*)", line):  # "<v Mara Lindqvist>Hello"
            units.append(Unit("", f"{spoken[1]}: {spoken[2]}"))
    return units


def _docx(path: Path) -> list[Unit]:
    """One unit per heading and the paragraphs under it. A "Heading 2" (or deeper) names the section;
    "Heading 1" is the document title, so its unit has no section.

    The body is read in document order, paragraphs AND tables (`iter_inner_content`). A table becomes
    Markdown: the header row and the '|---|' line are one unit marked `repeat`, then one unit per data row,
    under the section the table sits in. A paragraph after a table starts a new unit.

    NOT handled: merged cells (python-docx gives the merged text in each cell it covers; tried 2026-12-04),
    a table inside a table cell, text boxes, headers and footers. For those, and for scanned pages, a layout
    model (Azure Document Intelligence, Content Understanding, Amazon Textract) does better; decision 0010.
    A file with no tables gives the same units as before.
    """
    units: list[Unit] = []
    section = ""  # the heading we are under now
    open_: tuple[str, list[str]] | None = None  # the text unit being filled: (section, lines)
    # This also reads text a person does not see (white, 1 pt). The poisoned note depends on that.
    for block in DocxFile(str(path)).iter_inner_content():
        if isinstance(block, Table):
            if open_:
                units.append(Unit(open_[0], "\n".join(open_[1])))
                open_ = None
            units += _markdown_table([[cell.text for cell in row.cells] for row in block.rows], section)
            continue
        if not block.text:
            continue
        style = block.style.name if block.style is not None else ""
        heading = style.startswith("Heading")
        if heading:
            section = block.text if style != "Heading 1" else ""
        if heading or open_ is None:
            if open_:
                units.append(Unit(open_[0], "\n".join(open_[1])))
            open_ = (section, [])
        open_[1].append(block.text)
    if open_:
        units.append(Unit(open_[0], "\n".join(open_[1])))
    return units


def _docx_paragraphs_only(path: Path) -> list[Unit]:
    """BEFORE decision 0010: `Document.paragraphs` holds no tables, so a Word table is silently lost."""
    units: list[tuple[str, list[str]]] = []
    for p in DocxFile(str(path)).paragraphs:
        if not p.text:
            continue
        style = p.style.name if p.style is not None else ""
        if style.startswith("Heading") or not units:
            section = p.text if style.startswith("Heading") and style != "Heading 1" else ""
            units.append((section, []))
        units[-1][1].append(p.text)
    return [Unit(section, "\n".join(lines)) for section, lines in units]


def _markdown_table(rows: list[list[str]], section: str = "") -> list[Unit]:
    """The first row is the header. Header + '|---|' line: one `repeat` unit. Then one unit per row."""
    def line(cells: list[str]) -> str:
        return "| " + " | ".join(" ".join((c or "").split()).replace("|", "\\|") for c in cells) + " |"

    header, *body = rows
    top = Unit(section, line(header) + "\n|" + "---|" * len(header), repeat=True)
    return [top, *(Unit(section, line(row)) for row in body)]


def _pptx(path: Path) -> list[Unit]:
    """One unit per slide. The slide title names the section (the first slide is the title slide)."""
    units = []
    for number, slide in enumerate(Presentation(str(path)).slides):
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.extend(p.text for p in shape.text_frame.paragraphs if p.text)
        title = slide.shapes.title.text if number > 0 and slide.shapes.title is not None else ""
        if lines:
            units.append(Unit(title, "\n".join(lines)))
    return units


def _xlsx(path: Path) -> list[Unit]:
    """Each row becomes one line and one unit: 'cell | cell | cell'. The title and the header row are
    marked `repeat`: a chunk from the middle of the table is useless without them."""
    book = load_workbook(path, read_only=True)
    units = [Unit("", book.properties.title, repeat=True)]
    for sheet in book.worksheets:
        for number, row in enumerate(sheet.iter_rows(values_only=True)):
            line = " | ".join("" if cell is None else str(cell) for cell in row)
            units.append(Unit("", line, repeat=number == 0))
    return units


def _pdf(path: Path) -> list[Unit]:
    """A PDF has no tables, only characters and lines at positions on a page.

    pdfplumber looks for tables made of DRAWN lines (its default "lines" strategy). No table found: the PDF
    is read as before (`_pdf_plain`), so the corpus PDFs give the same units as before. A table found: the
    page is read top to bottom; text outside the tables goes through the same heading guess, and each table
    becomes Markdown rows (`_markdown_table`). A table that ends a page and goes on at the top of the next
    page with the same columns is ONE table; a header row repeated on the new page is dropped, so the header
    appears once, on top of every chunk, not once per page.

    NOT handled, on purpose: tables without drawn borders (aligned text only), merged cells, a table that
    goes on without its header and with different column widths, scanned pages (no text layer at all).
    That is the job of a layout model: Azure Document Intelligence layout, Azure Content Understanding,
    Amazon Textract. See decision 0010.
    """
    with pdfplumber.open(path) as pdf:
        found = [page.find_tables() for page in pdf.pages]
        if not any(found):
            return _pdf_plain(path)  # no ruled table: exactly the old reading
        items: list[list] = []  # ["line", text] or ["table", rows], in reading order
        for page, tables in zip(pdf.pages, found):
            boxes = [t.bbox for t in tables]

            def outside(obj, boxes=boxes) -> bool:  # this character is not inside any table
                x, y = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
                return not any(x0 <= x <= x1 and top <= y <= bottom for x0, top, x1, bottom in boxes)

            on_page = [(ln["top"], "line", ln["text"]) for ln in page.filter(outside).extract_text_lines()]
            on_page += [(t.bbox[1], "table", t.extract()) for t in tables]
            for number, (_, kind, value) in enumerate(sorted(on_page, key=lambda item: item[0])):
                last = items[-1] if items else None
                if kind == "table" and number == 0 and last and last[0] == "table" and len(last[1][0]) == len(value[0]):
                    # The table goes on from the last page. Drop its header if the page repeated it.
                    last[1].extend(value[1:] if value[0] == last[1][0] else value)
                else:
                    items.append([kind, value])
    units: list[Unit] = []
    lines: list[str] = []
    for kind, value in items + [["table", None]]:
        if kind == "line":
            lines.append(value)
            continue
        if lines:
            units += _pdf_sections(lines, first=not units)
            lines = []
        if value:
            units += _markdown_table(value, units[-1].section if units else "")
    return units


def _pdf_plain(path: Path) -> list[Unit]:
    """Plain text from pypdf, one unit per guessed heading. A table comes out as loose lines: no borders,
    a wrapped cell on several lines, the header again on every page."""
    lines = "\n".join(page.extract_text() for page in PdfReader(path).pages).split("\n")
    return _pdf_sections(lines)


def _pdf_sections(lines: list[str], first: bool = True) -> list[Unit]:
    """One unit per heading and the lines under it.

    SIMPLIFICATION: a line is a heading when it is short, has no full stop at the end, and the line before
    it was complete. Long paragraphs wrap onto several lines, so "no full stop" alone is not enough.
    A real reader looks at the font (bold, bigger) or uses a layout model.
    `first`: the first line of these lines is the document title (no section).
    """
    units: list[tuple[str, list[str]]] = []
    complete = True  # was the line before the end of a paragraph (or a heading)?
    for line in lines:
        looks = complete and len(line) < 60 and not line.endswith(".")
        heading = not units or looks
        if heading:
            units.append(("" if (not units and first) or not looks else line, []))
        units[-1][1].append(line)
        complete = heading or line.endswith(".")
    return [Unit(section, "\n".join(text)) for section, text in units]
