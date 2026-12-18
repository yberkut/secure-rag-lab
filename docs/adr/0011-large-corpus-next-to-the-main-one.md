# 0011. A large made-up corpus NEXT TO the main one, with its own golden set

- **Stage:** lessons 02 to 11. **Date:** 2026-12-05.
- **Status:** replaced by decision 0014 (one world, two sizes) on 2026-12-18. Before that: the Operator chose
  option B on 2026-12-05; Claude built it.

## Context

The main corpus is small: 256 documents, 44,295 tokens, median 95 tokens, six documents longer than one
chunk, 23 golden questions for chunking (15 normal, 8 long). Almost every document is one chunk. So the
measures for chunk size, context, structure and neighbours move by one question at a time, and the lessons
are full of "honest about the lab" warnings. The Operator: he sees "only apologies" and wants bigger and more
documents, so that the results mean something.

## Two options

- **A. Grow the main corpus.** Replace `data/generated/` and `eval/golden.yaml` with a bigger set.
- **B. A large corpus next to it.** A new command writes `data/generated-large/` and `eval/golden-large.yaml`.
  The measuring commands get a `--large` flag. The main corpus stays byte for byte the same.

## I pick B, because

- All 17 lessons quote the output of the main corpus, and 151 tests stand on it. A would make every lesson
  wrong. With B the old lessons stay true and the new numbers are a separate
  block.
- The pattern exists already: `data/tables-demo/` (decision 0010) lives beside the corpus too.

What was built:

- `uv run python -m lab.datagen.large` (`src/lab/datagen/large.py`, `large_long.py`), own seed 20261205:
  2,082 documents, 786,180 tokens, median 100 tokens. 1,932 short documents in the formats and with the rights
  of the main corpus, for 360 other made-up companies. 150 long documents, 1,818 to 5,949 tokens, in six
  families with their own sections and facts (memos, quarterly reviews, six kinds of policy in four years,
  meeting transcripts, due diligence reports, side letters). Look-alikes on purpose; only the first section
  names the company or year; each section mixes its own topic sentences with its facts, and section lengths
  are random, so answers sit at the start (32), middle (44) and end (24) of their documents.
- Golden set: 50 normal and 100 long questions. A long answer is in its document exactly once.
- `--large` on `evaluate` (also `--compare`), `hnsw_demo`, `cost`. Vectors go to `.cache/vectors-large/`, in
  batches, shortest texts first, saved after each batch. Vector search on the large corpus uses numpy for the
  same cosine (`VectorIndex(fast=True)`): the loop by hand takes seconds per question on 8,000+ chunks.
- `tests/test_large.py`: size, rights, six families, look-alike quarters, golden answers in sources the asker
  can see, the committed golden file equals the generator, fast search = loop by hand.

## What it measured (2026-12-05, top 5, each cell keyword / vector / hybrid)

| Setting | normal (50) hit | long (100) hit | long MRR |
|---|---|---|---|
| fixed 510/128, none | 50/49/50 | 29/26/27 | 0.18/0.17/0.19 |
| fixed 256/64, none | 50/49/50 | 25/22/22 | 0.15/0.14/0.15 |
| fixed 128/32, none | 50/49/50 | 23/24/26 | 0.12/0.13/0.15 |
| fixed 128/32, prefix | 50/50/50 | 88/70/83 | 0.71/0.48/0.64 |
| fixed 256/64, prefix | 50/50/50 | 88/66/79 | 0.68/0.44/0.54 |
| structure 256/64, none | 50/49/50 | 23/19/24 | 0.13/0.12/0.13 |
| structure 256/64, prefix | 50/50/50 | 88/67/83 | 0.67/0.45/0.57 |
| structure 256/64, prefix, neighbours 1 | 50/50/50 | 89/73/86 | 0.67/0.53/0.61 |
| fixed 510/128, prefix | 50/50/50 | 82/69/83 | 0.66/0.47/0.59 |

- Where it disagrees with the main corpus: a smaller chunk does not help vector search on long questions;
  keyword, not hybrid, is best on this corpus; prefix also lifts normal questions.
- HNSW on the 3,486 real vectors (510/128) with the 150 real questions: recall@10 0.799 / 0.913 / 0.983 at
  efSearch 16 / 64 / 256; on 50,000 blends of them 0.852 / 0.969 / 0.997.
- Cost scaled to 1,000,000 documents: embedding USD 9.28; contextualization USD 463.15 without cache,
  USD 214.78 with cache.
- Time on this machine: generation about 30 to 70 s; reading (cracking) the corpus about 60 s per run;
  embedding 3,486 chunks at 510/128 353 s, all three fixed sizes 717 s; a run with cached vectors about 40 s.

## What we lose

- **Smaller than proposed.** The proposal was about 300 long documents. This machine embeds about 1,600
  tokens per second (bge-small on CPU, measured 2026-12-05). One chunk setting on the corpus is about a million
  tokens with overlap: 6 to 12 minutes. 300 long documents would double that for every setting, and the
  lessons need about ten settings. 150 long documents keep a full set of lesson runs near one hour.
- **Still templates.** The sentences are made from word lists. There are far more of them than before, but a
  real corpus has more varied language, tables and noise. Look-alikes are made on purpose; their share in a real
  company is unknown.
- **Two corpora to keep in mind.** A lesson number must say which corpus it comes from.
- **Numpy for the large corpus only.** The main corpus keeps the loop by hand, so its outputs stay the same to
  the last digit; the two paths can differ in the last digits of a score.
- The first run of each new chunk setting is slow (minutes, not seconds). Later runs read the cache.
