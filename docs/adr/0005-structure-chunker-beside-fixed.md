# 0005. A structure-aware chunker next to the fixed one; fixed stays the default

- **Stage:** 2 (lesson 07). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Fixed-size chunking cuts a table row, a section or a speaker turn in the middle, and the chunks of a table
lose the header row (decision 0002, "known weak points"). `crack.py` now gives units (a section under a
heading, a slide, a row, a speaker turn, the head and body of a mail). `chunk.py` has
`chunk_by_structure`: pack whole units, cut a unit only when it alone is too big, repeat the table's
title and header row on top of every chunk, keep the section heading on the chunk.
`expand.py` adds N neighbour chunks after search ("small chunk to search, bigger context to answer").

## Two options

- **A. Make structure the default.**
- **B. Keep fixed as the default; structure is a flag** (`--chunker structure`), measured beside it.

## I pick B, because

- Measured (`uv run python -m lab.rag.evaluate --compare`, top 5), long questions, hit and MRR,
  keyword/vector/hybrid:

  | chunker, size | no context | prefix context |
  |---|---|---|
  | fixed 510 | 6/6/7, 0.53/0.30/0.49 | 8/8/8, 0.84/0.82/0.92 |
  | structure 510 | 7/6/7, 0.54/0.32/0.39 | 8/8/8, 0.84/0.68/0.85 |
  | fixed 128 | 6/6/7, 0.62/0.56/0.57 | 8/7/8, 0.92/0.73/1.00 |
  | structure 128 | 6/6/6, 0.62/0.39/0.46 | 8/7/8, 0.91/0.73/0.90 |

- Structure alone does not help on our golden set (hybrid MRR is lower: 0.39 vs 0.49 at 510); context does. The misses are "the twin document wins",
  and clean borders do not fix that.
- Neighbour expansion (`--neighbours 1`) changed almost nothing on these questions (structure 128: vector
  6 -> 7 of 8; fixed 128: no change). It helps when the hit is next to the answer, not when the hit is in
  the wrong document.
- The fixed chunker now keeps whole words (a window ends before a word that would not fit), so the one
  real difference left is where the borders are, not broken words.
- Structure still matters for the answer: the deal ledger's 3 chunks all start with the header row
  (fixed: chunks 2 to 4 have no header), and a section is not split across two chunks.

## What we lose

- Two chunkers to keep and explain.
- The PDF heading test is a guess (short line, no full stop, after a complete line). A layout model or
  the font would be better.
- Our golden questions check retrieval, not the answer. The gain of whole sections and header rows shows up
  in the answer (stage 3), which we do not measure yet.
