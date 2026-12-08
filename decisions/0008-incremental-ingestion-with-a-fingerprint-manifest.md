# 0008. Incremental ingestion: a manifest of fingerprints, stable chunk ids, retries and a dead-letter list

- **Stage:** 1 and 8 (lesson 12). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Requirement O1: a new document is in the answers within 1 hour, a deleted one is gone within 1 hour. O2: a
change of rights works within 1 hour. The embedding service can say "429 Too Many Requests". Until now every
command built the whole index again in memory.

## Two options

- **A. Full re-index on every run.** Crack, chunk and embed everything; throw the old index away.
- **B. Incremental pass.** Keep a manifest on disk: for each document a fingerprint (sha256 of the file bytes,
  its rights and the chunk settings) and its chunk ids. Skip the same fingerprint; replace the chunks of a
  changed document; remove all chunks of a document that is gone.

## I pick B, because

- Measured (`uv run python -m lab.rag.ingest`, on a copy of the data): the first pass embedded 256 documents
  into 299 chunks in 37.7 s; the second pass with no change skipped all 256 in 0.04 s, with 0 embedding calls.
  One changed file and one deleted file: 1 changed, 1 deleted, 1 chunk written, 1 chunk removed, 0.05 s.
- Chunk ids are `doc_id#0000`: a changed document overwrites its own chunks; ids past the new end are removed.
- The rights are part of the fingerprint, so a change of rights alone re-writes the chunks (O2).
- Retries follow the usual advice: retry only what may pass (429, timeout), wait longer each time with a random
  part, stop after a fixed number of attempts. With `--flaky 3`: 3 retries, 0 failed. With `--flaky 4` and
  4 attempts: one document goes to the dead-letter list, the pass goes on, the next pass picks it up.

## What we lose

- The source is still a folder and `manifest.jsonl`. A real connector asks SharePoint or the mail server
  what changed (a delta); here we hash every file on every pass.
- The manifest is written once, at the end of a pass. A crash in the middle repeats work (safe, but slower).
- A new embedding model is not in the fingerprint: changing the model needs a manual full re-index
  (delete `.cache/index`).
- Embedding batches are per document. Across documents, batching would make fewer calls.
- The store is JSON files on disk loaded into memory, not a database.
