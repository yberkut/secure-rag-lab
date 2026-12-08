# 0007. Code checks before and after the model; the model is not trusted to cite

- **Stage:** 3 (lesson 09). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Requirement N2: the system does not make things up; with no good answer it says "I don't have an answer".
F2: every answer has citations. O4: a trace of every request. There is no real LLM in this lab: models are
fakes behind the `Model` protocol (`answer.py`), so the checks must be in code we can test.

## Two options

- **A. Trust the prompt.** Tell the model "answer only from these chunks, cite ids, else say I don't have an
  answer", and pass its text to the user.
- **B. Prompt plus code checks.** The same prompt, and code around the model:
  before it, no relevant chunk means no model call; after it, every cited id must be among the retrieved ids
  and there must be at least one citation, else the answer is replaced by "I don't have an answer".

## I pick B, because

- The checks catch two failures the prompt cannot stop, measured with fakes
  (`uv run python -m lab.rag.answer "How many days of paid time off do I get per year?" --user kim --model ...`):
  `bad-citation` cites `compensation-2026#0000`, which was never retrieved: replaced. `no-citation` answers
  "30 days" from nowhere: replaced. `honest` keeps its answer.
- The check before the model saves a call and keeps one path for "forbidden" and "unknown": Leo's F04 and an
  unknown question both end at "nothing relevant found: model not called" with the same words (N3).
- Each request leaves one JSON line in `.cache/traces.jsonl`: who, question, retrieved ids, prompt tokens,
  raw answer, final answer, reason. A wrong answer can be traced to retrieval (wrong ids) or to generation
  (right ids, wrong text).

## What we lose

- A real citation on an off-topic chunk passes. Measured: U03 (parental leave in Japan) gets "Parental leave is
  16 weeks ... [employee-handbook#0000]". Catching that needs the model to follow the rule, or a groundedness
  check of the answer against the chunk. Not built.
- The "nothing relevant" gate is a fixed BM25 score (4.0). Measured on the golden set it stops U01, U02, U04,
  U05, F01, F04 and lets all 15 normal questions through, but it does not stop U03 (7.24). A score threshold
  depends on the collection: new documents move it.
- Prompt tokens are counted with the embedding model's tokenizer, not an LLM's.
