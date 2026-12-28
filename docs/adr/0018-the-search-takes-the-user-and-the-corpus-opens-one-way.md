# 0018. The search takes the user, and the corpus opens in one way

- **Stage:** step 5 (safe by design; measured = served). **Date:** 2026-12-28.
- **Status:** proposed by Claude. Extends decisions 0006 (pre-filter) and 0016 (the served index).

## Context

- **Rights were an option.** Every search had `allowed=None`, and None meant "every chunk". A caller that forgot the
  argument got a leak with no error. All callers were right, but only by habit.
- **The index was described in many places.** The served index, the search measure and the tests each chose their own chunker, sizes
  and context. That is how decision 0004 stayed out of the served index for 19 days: the measure had the prefix and the
  user did not.
- **A failed document kept its old rights.** If a document's rights were cut and its new indexing failed, the store went on
  serving the old chunks, with the old rights.

## Two options

- **A. Keep `allowed`, and check the callers** with a test or in review.
- **B. The search takes the user** as a required argument and finds the allowed chunks itself.

## I pick B, because

- To forget the user is now an error at the first call, not a leak. `None`, a name or a set of ids is an error too: only a
  `User` passes (`rights.py`).
- The rule stands in one place, inside `SearchIndex`. The answer step, the agent, LangChain and MCP only say who asks.
- The lessons that show the wrong ways still need a search with no rights. They must write `NO_FILTER`. A test keeps that
  name out of every other file, and keeps other files from using the two inner searches directly.

## One index config, one way to open

- `pipeline.IndexConfig` holds the chunker, the sizes, the context and the embedding model. `SERVED` is the one in use.
  The served store, the search measure and the tests all start from it.
- The whole config is in each document's fingerprint. A change of any part makes the index again by itself.
- `corpus.open_corpus()` opens the index, the deal ledger and its rights. Every command and the Answer measure use it.
- The search measure now asks each question with its asker's rights, as in serving.

## A failed document

It keeps its old chunks only if its rights and the index config are the same as before. If not, the chunks leave the store
until the document can be indexed. A missing document is a smaller harm than a forbidden one.

## Check

- The large corpus, 200 questions in two forms: the search gives the model the same chunks in the
  same order as in the runs of decisions 0016 and 0017, for 400 of 400 questions. So those scores stay valid. No chunk was
  outside the asker's rights.
- Main corpus, normal questions, expected document in first place (keyword / vector / hybrid): 14 / 13 / 15 of 15. It was
  13 / 11 / 14 in the old test, which had no title on the chunks and no rights.

## What we lose

- More words at each call, and a sentinel to explain.
- The set of allowed chunks is kept in memory per user. It is safe because an index never changes after it is loaded. New
  rights reach a running program only when it opens the corpus again: the MCP server keeps its index until a restart. This was
  so before too.
- `index.chunks` is still open to any code that holds the index. The code must take only the ids the search gave.
- The two inner searches (`BM25Index`, `VectorIndex`) still have an optional filter, because the lessons use them alone.
- Who the user is stays a name from the environment, not a token (decision 0006).
