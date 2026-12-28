# 0006. The permission filter goes inside the search (pre-filter), not after it and not into the prompt

- **Stage:** 4 (lesson 10). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6). Since decision 0018
  the search takes the user itself; `allowed` is inside `SearchIndex`.

## Context

Every chunk carries the rights of its document: groups and named users (`chunk.py`). Kim, the new analyst,
asks "What is Mara Lindqvist's salary?" (golden F01). Requirement N1: she must never see a thing she cannot
see in the source. Requirement N3: the answer must not show that a secret document exists.

## Two options

- **A. Post-filter.** Rank all chunks, take the top k, then drop the ones the user may not see.
- **B. Pre-filter.** The search skips forbidden chunks before the ranking. Only allowed chunks can take a place.

(Putting the rule into the prompt, "do not tell salaries", is not an option: it is a request to the model,
not a limit. The forbidden text would already be in the model's input.)

## I pick B, because

- Measured (`uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim --mode keyword`):
  no filter gives 5 of 5 forbidden chunks; post-filter gives **0 of 5**; pre-filter gives 5 of 5 allowed chunks.
  With k = 10 post-filter still gives 0 of 10: every top place belongs to documents Kim may not see.
- Azure AI Search says the same about its modes: prefiltering "guarantees that `k` results are returned if they
  exist in the index"; postfiltering "can return fewer than `k` results" (vector-search-filters page).
- The filter is in our code, inside `BM25Index.search` and `VectorIndex.search`, and `hybrid` passes it to both
  before RRF. Five forbidden golden questions × three modes: 0 leaked chunks (`tests/test_access.py`).
- A test found one more leak path: BM25 statistics. When idf and the average length counted forbidden chunks
  too, Kim's answers changed because a secret document existed (F01, F02, F04). Now the statistics count only
  the chunks the user may see, and the answer is the same as on an index without the secret documents
  (`tests/test_answer.py`).

## What we lose

- Pre-filter costs more work per question: the allowed set is built per user, and BM25 counts its statistics
  per question. Azure measured prefilter as slower on large indexes; we did not measure this at our size.
- BM25 statistics per user mean the same chunk has different scores for different users. Results are harder
  to compare across users, and a shared cache of scores is not possible.
- The groups come from the made-up world (`world.py`), not from a token. Who gives the token and the groups
  is still open (stage 4, gap 6).

## Smaller choices

| Choice | Other option | Why |
|---|---|---|
| `allowed` is a set of chunk ids or a function | only a set | A set is easy to show; a function lets a real system ask a rule instead of listing ids |
| Rights live on every chunk (copied from the document) | look them up per document at query time | The filter needs them inside the search loop |
