"""Two demo files with one long table each, for lesson 07 (tables in Word and PDF). NOT part of the corpus.

    uv run python -m lab.datagen.tables_demo                 # writes data/tables-demo/ (not in git)
    uv run python -m lab.datagen.tables_demo --out DIR

The same fund world and seed as the corpus (world.py), so the numbers match the deal ledger. The files are
kept out of data/generated on purpose: every lesson quotes the corpus (256 documents, 298 chunks, the golden
set), and these files must not move those numbers.

    portfolio-review.docx   two paragraphs, a real Word table (30 deals x 6 columns), one paragraph
    portfolio-review.pdf    the same content; the table is drawn with cell borders and crosses a page break

The table is about 600 tokens, so a fixed-size chunk of 256 tokens cuts it.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from fpdf import FPDF

from .world import FUND, PEOPLE_BY_ID, SEED, build_world

TITLE = f"{FUND} portfolio review: the last 30 deals"
HEADER = ("Company", "Sector", "Round", "Year", "Amount (USD m)", "Lead partner")
BEFORE = (
    ("This memo reviews the thirty most recent deals of the fund for the partners meeting. The table below "
    "lists each deal with its round, year, amount and the partner who led it."),
    ("Amounts are the fund's own cheque in millions of US dollars, not the size of the whole round. "
    "Follow-on rounds appear as separate rows."),
)
AFTER = ("The partners will discuss the reserve for follow-on rounds at the next meeting. "
         "Questions about single deals go to the lead partner named in the table.")


def rows(seed: int = SEED) -> list[tuple[str, ...]]:
    """The 30 most recent deals, oldest first."""
    world = build_world(seed)
    deals = sorted(world.deals, key=lambda d: d.date)[-30:]
    return [(world.company(d.company_id).name, world.company(d.company_id).sector, d.round, str(d.date.year),
             f"{d.amount_musd:g}", PEOPLE_BY_ID[d.lead_partner].name) for d in deals]


def write_docx(path: Path, table: list[tuple[str, ...]]) -> None:
    d = Document()
    d.core_properties.title = TITLE
    d.add_heading(TITLE, level=1)
    for p in BEFORE:
        d.add_paragraph(p)
    t = d.add_table(rows=1, cols=len(HEADER))
    t.style = "Table Grid"  # visible borders in Word; the reader does not need them, the XML has the cells
    for cell, text in zip(t.rows[0].cells, HEADER):
        cell.text = text
    for row in table:
        for cell, text in zip(t.add_row().cells, row):
            cell.text = text
    d.add_paragraph(AFTER)
    d.save(path)


def write_pdf(path: Path, table: list[tuple[str, ...]]) -> None:
    pdf = FPDF()
    pdf.set_title(TITLE)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, TITLE, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for p in BEFORE:
        pdf.multi_cell(0, 6, p, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 10)
    # fpdf2 draws every cell border; on a new page it repeats the heading row (as printed reports do).
    with pdf.table(line_height=7.5, col_widths=(34, 22, 18, 12, 24, 30),
                   text_align=("LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT", "LEFT")) as t:
        for values in (HEADER, *table):
            r = t.row()
            for v in values:
                r.cell(v)
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, AFTER, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def generate(out: Path, seed: int = SEED) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    table = rows(seed)
    docx, pdf = out / "portfolio-review.docx", out / "portfolio-review.pdf"
    write_docx(docx, table)
    write_pdf(pdf, table)
    return [docx, pdf]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/tables-demo"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    for path in generate(args.out, args.seed):
        print(path.as_posix())


if __name__ == "__main__":
    main()
