# 0016. The served index has the document's title on every chunk

- **Stage:** search, after step 4. **Date:** 2026-12-23.
- **Status:** proposed by Claude; the Operator explains it before the step closes (rule 6). Puts decision 0004 into the
  served index.

## Context

Decision 0004 chose a free prefix (title, source folder) in front of every chunk for the search. Only the evaluation
command could use it. The index that the answer step, the agent and the MCP server open (`ingest.py`) never had it.

On the large corpus this costs a lot. A chunk from the middle of a long document does not say which document it is
from, and 2,009 documents have many alike. Hybrid search found the right chunk in its top 5 for 6 of 25 long questions.

## Two options

- **A. Title only:** the title, an empty line, the chunk.
- **B. The prefix of decision 0004:** "Document: title", "Source: folder", an empty line, the chunk.

Only the search reads this text. The model and the user get the chunk as it was.

## Results

No LLM ran. The right chunk holds the expected fact and is in an expected document; every search runs with the
asker's rights. Hybrid search, top 5, on 510-token chunks:

| Corpus, form | Type | No context | A. Title | B. Prefix |
|---|---|---|---|---|
| large, plain | long | 6 / 25 | 23 / 25 | 23 / 25 |
| large, live | long | 6 / 25 | 21 / 25 | 21 / 25 |
| large, plain | normal, version, Injection | 45 / 45 | 45 / 45 | 45 / 45 |
| large, live | normal, version, Injection | 44 / 45 | 45 / 45 | 45 / 45 |
| large, plain | multi-hop | 2 / 15 | 2 / 15 | 2 / 15 |
| large, live | multi-hop | 2 / 15 | 3 / 15 | 3 / 15 |
| main, plain | long | 7 / 8 | 8 / 8 | 8 / 8 |
| main, plain | normal | 15 / 15 | 15 / 15 | 15 / 15 |

## I pick B, because

- A and B find the same number of questions. The order inside the top 5 differs a little both ways: B is better on version
  questions (MRR 0.55 against 0.48, plain) and on the main corpus's long ones (0.94 against 0.84), A on the large corpus's
  long ones (0.69 against 0.65). That is too small to choose by.
- B already exists, has tests, and is what decision 0004 measured. A would be a second way to do the same.

## The keyword gate stays at 4.0

The prefix changes keyword scores, so the threshold was checked again. No normal, long, version, Injection or multi-hop
question falls below it, on either corpus. The weakest scores 5.10 (4.57 before). Questions to refuse that it stops
on the large corpus: 15 of 100 plain (12 before) and 18 of 100 live (16 before).

## What we lose

- The index must be built again once: for the large corpus 15 minutes here, with tests running next to it. The
  fingerprint now holds the title, the path and the kind of context, so this happens by itself, and a new title alone
  also counts as a change.
- A full chunk plus the prefix is longer than the embedding model reads, so the vector does not see the last words of the
  chunk. With fixed chunks these words are also in the next chunk (overlap 128 tokens), and keyword search sees them all.
- Multi-hop questions are not helped: they need two documents, and one search finds one.

## Not measured

Only the search is measured. Whether the model gives more right answers with these chunks needs a run of the real
model. The scores in the README are from the index without the prefix.
