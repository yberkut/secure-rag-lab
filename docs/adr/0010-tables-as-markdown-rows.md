# 0010. Tables in Word and PDF become Markdown rows with a repeated header

- **Stage:** 2 (lesson 07). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Until now only Excel tables were handled: `_xlsx` gives one unit per row and marks the title and header row
`repeat` (decision 0005). Word and PDF were not:

- **Word.** `_docx` read `Document.paragraphs`. python-docx says that list holds "The Paragraph instances
  in the document"; tables are a separate list. So a Word table was **silently lost**. On the demo memo:
  514 characters and 1 unit without the table, 2,716 characters and 33 units with it.
- **PDF.** A PDF has no tables. pypdf: "Typically, tables are just absolutely positioned text." Plain text
  of the demo PDF: rows with no cell borders, "industrial software" broken onto two extra lines, the header
  row twice (once per page), and the heading guess turns every row into a "section" (37 units).

The corpus has no Word tables and no ruled PDF tables, so the demo files live outside it:
`uv run python -m lab.datagen.tables_demo` writes `data/tables-demo/` (not in git; same world and seed).

## Two options

- **A. A table is one block.** Keep the table's text as one unit; if it is bigger than a chunk, windows cut
  it like any long text.
- **B. Markdown rows with a repeated header.** One unit per data row, `| a | b | c |`; the header row and
  the `|---|` line are one unit marked `repeat`. The structure chunker puts it right above the first row of
  every chunk that holds rows. The same rule for xlsx, docx and pdf; only the reading differs:
  docx in document order (`iter_inner_content`), pdf with pdfplumber's table finder on drawn lines.

## I pick B, because

- A row without its header means nothing: "| Garrow Credit | fintech | Series A | 2026 | 9 |" does not
  say that 9 is the amount in USD million. With B every chunk with rows carries the header.
- Measured on the demo PDF (800 tokens, size 256, overlap 64): fixed gives 4 chunks, and 3 of them start
  in the middle of a row (`| industrial software | Series A ...`). Structure gives 4 chunks; chunk 0 starts
  with the title, chunks 1 to 3 start with the header row; no row is cut, no row is in two chunks.
- The PDF table crosses a page break and the PDF repeats its header on page 2. B treats it as one logical
  table: the repeated header is dropped, so the header is repeated per chunk, not per page.
- It changes nothing for the corpus: a PDF with no ruled table is read exactly as before (pypdf), and a docx
  with no table gives the same units. Proof: `evaluate` and `show formats` print byte for byte the same,
  and the chunks of both chunkers at 510, 256 and 128 tokens are the same (checked 2026-12-04).

## What we lose

- **Tables without drawn borders, merged cells, scanned pages.** pdfplumber's default strategy uses "the
  page's graphical lines" as cell borders; its README says it "Works best on machine-generated, rather than
  scanned, PDFs." A PDF table made of aligned text only is read as plain text, as before. A merged cell in
  Word comes out repeated in each cell it covers (tried on 2026-12-04); in PDF not tried. That is the job
  of a layout model: Azure Document Intelligence layout, Azure Content Understanding (it "recognizes cross-page tables"), Amazon Textract. Sources: `RESOURCES.md`.
- **One table per document is handled well.** The `repeat` units of a document are one header; with two
  tables both headers would go on every chunk with rows. Text after the table also gets the header (we do
  not track where a table ends).
- **Search does not count.** "Total amount led by Ingrid Okafor in 2024" needs all rows, not the top 5
  chunks. Numbers that must be added up go through a tool (lesson 13), not through retrieval.
- A new dependency (pdfplumber, MIT) and one more pass over every PDF in ingestion (it looks for tables
  even when there are none). Measured on this machine: cracking all 256 documents takes 2.2 s instead of
  1.5 s.
