# 0004. Index each chunk with a free prefix (title, source, section); keep LLM context as a measured option

- **Stage:** 2 (lesson 06). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

A chunk from the middle of a long document does not say what it belongs to. "Gross margin was 58 percent
last year." is in two memos with the same template. The search cannot tell them apart.
`src/lab/rag/contextualize.py` puts a context in front of the chunk text for the index (embedding and BM25);
the user and the LLM still get the original chunk.

## Two options

- **A. LLM context,** as in Anthropic's "Contextual Retrieval": an LLM reads the whole document and the
  chunk and writes 50 to 100 tokens of context for every chunk.
- **B. Prefix,** with no model: document title, source folder, and section heading if the chunker knows it.

## I pick B for now, because

- Measured on the 8 long questions (`uv run python -m lab.rag.evaluate --compare --contexts none,prefix,fake-llm`,
  top 5, fixed chunks 510/128):

  | context | long hit (keyword/vector/hybrid) | long MRR (keyword/vector/hybrid) |
  |---|---|---|
  | none | 6/6/7 | 0.53/0.30/0.49 |
  | prefix | 8/8/8 | 0.84/0.82/0.92 |
  | fake LLM (title + first sentence) | 8/8/8 | 0.84/0.84/0.91 |

- The prefix gets all 8 of 8 for free. On our data the missing context is mostly "which document", and
  the title says that.
- Normal questions barely move (none 15/14/15, prefix 15/13/15, fake LLM 15/14/15): their documents are one
  chunk with the title already in it. The prefix costs vector one normal question: the same "Document:" and
  "Source:" lines on every chunk make all vectors a little more alike.
- LLM context costs one call per chunk; `cost.py` estimates it. No API key here (rule 4 and the lab's rules).

## What we lose

- The "fake LLM" row is not an LLM. It is a TEST FAKE (title + first sentence). It says nothing about what
  a real model would write. A real LLM context can say more than the title ("this section is about the
  2026 per-day meal limit"); we did not measure that.
- With chunk size 510, any context makes the text longer than the model reads (510 tokens): the model cuts
  the end of the chunk without a warning. BM25 still sees it. A smaller chunk size avoids it.
- The prefix helps only where the title tells the documents apart. Two chunks of the SAME document still
  look alike.
