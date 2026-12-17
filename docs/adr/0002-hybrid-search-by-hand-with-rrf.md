# 0002. Search is hybrid: BM25 and vector, merged with RRF, all in our own code

- **Stage:** 2. **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Staff ask two kinds of questions. Some have exact strings: a company name, a date, "capital call 3".
Some are in their own words: "What do I need to do before I buy a listed share for myself?"
The search must work on this machine, with no cloud (rule 4), and the Operator must be able to explain every
line (rule 1).

## Two options

- **A. One search only.** Keyword (BM25) or vector, not both. One index to build and keep.
- **B. Hybrid.** Run both, then merge the two lists by position with RRF (`1 / (60 + position)`).

## I pick B, because

- Each search misses things the other finds. Measured on the 15 normal golden questions
  (`uv run python -m lab.rag.evaluate`, pinned in `tests/test_evaluate.py`):

  | Expected document is… | keyword | vector | hybrid |
  |---|---|---|---|
  | first | 13/15 | 11/15 | 14/15 |
  | in the top 5 | 15/15 | 14/15 | 15/15 |

- N09 has an exact name and date ("Zarvik Route", "26 April 2025"). Keyword puts the right call first.
  Vector does not have it in its top 5.
- N10 ("At what pre-money valuation did we sign the term sheet with Tallis Credit?"): vector puts the right
  document first, keyword second.
- The scores cannot be added: BM25 gave 11.7 for N09, cosine gave 0.69. RRF looks only at the position, so
  neither scale wins by size.
- RRF is 6 lines of our own code (`src/lab/rag/rrf.py`).

## What we lose

- Two indexes over the same chunks. We keep them in sync ourselves.
- Two searches for every question: more time. Not measured yet.
- RRF does not know how well a chunk matched. It knows only the position.
- **The data does not prove much.** Keyword alone already finds 15/15 in the top 5. The documents come from
  templates, so the questions share words with them (decision 0001 named this risk). The case for vector is
  weak on this data. Real questions in people's own words would test it better.

## Smaller choices made in this sitting

| Choice | Other option | Why |
|---|---|---|
| Chunk size is counted in tokens of the embedding model (Operator, 2026-12-04) | count words | The model's limit is in its own tokens: "Varnholt Capital proposes to invest USD 7.0 million." is 8 words but 13 tokens |
| Chunk 510 tokens, overlap 128 | 512 and 128, as in lesson E02 | Measured: this model reads 512 tokens and uses 2 for its own marks. 512 would lose 2 tokens without a warning |
| Real local model: `BAAI/bge-small-en-v1.5` through `fastembed` (Operator, 2026-12-04) | fake embedder only | A fake catches the same words, not meaning. The comparison of keyword and vector would be false |
| Exhaustive vector search | HNSW | 254 chunks. Exhaustive is exact, and lesson E01 keeps it as the reference for recall. HNSW is not built |
| Fixed-size chunking | structure-aware | Rule 1: the simplest form first |

## Simplifications (marked `SIMPLIFICATION` in the code)

- `crack.py`: document id, title and rights come from `manifest.jsonl`. A real connector asks the source system.
- `bm25.py`: `terms()` is lower case plus runs of letters and digits. A real engine has an analyzer (stems, stop words).
- `search.py`: the two searches run one after the other, not at the same time.
- Both indexes live in memory. They are built again on every run. There is no database.
- `FakeEmbedder` and `WordTokenizer` are test fakes. They are marked `TEST FAKE`.

## Known weak points (not fixed in this sitting)

- **Tables.** Fixed-size chunking cuts the deal ledger in the middle of a row, and chunks 2 to 4 have no
  header row. Lesson E02: keep the table as Markdown, cut between rows, repeat the header.
- **The same mail in several mailboxes.** "Capital call notice 3" is in 5 mailboxes with the same score.
  The expected copy (Tomas) lands at place 3 to 5 by chance. The permission filter of sitting 2 leaves the
  asker only their own copy.
- **No permission filter yet.** Every search sees every chunk.
