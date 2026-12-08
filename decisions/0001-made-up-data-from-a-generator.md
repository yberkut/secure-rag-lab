# 0001. Made-up data comes from a code generator, not from an LLM

- **Stage:** 0. **Date:** 2026-12-03. **Status:** proposed by Claude; the Operator explains it before stage 0 closes.

## Context

The lab needs 200-300 documents of a made-up fund, with rights, and a golden set whose answers we can trust.

## Two options

- **A. An LLM writes the documents.** Rich, varied language, close to real memos and mails.
- **B. A Python generator writes them from one made-up world** (people, deals, rules), with templates.

## I pick B, because

- The answers in the golden set come from the same world as the documents. They cannot drift apart, and a
  test checks every answer (`tests/test_golden.py`).
- Same seed, same data. Every later stage measures against the same input.
- No model and no network: rule 4 and requirement E3.
- `manifest.jsonl` keeps the true text of every file. Stage 1 can check its own cracking against it.

## What we lose

- Template language is narrow. Retrieval may look better here than on real documents.
- Mitigation: the plain-language questions in the golden set do not copy the document wording
  ("What do I need to do before I buy a listed share for myself?"). If the search gets too easy, stage 2 can
  add LLM-written paraphrases on top of the same facts.

## What is in the data on purpose

- A salary file only HR and the CEO see (N1, golden F01).
- Two code-named deals only partners see (golden F03).
- Mail with the mailbox as its right; the same mail sits in several mailboxes (stage 1: dedup).
- A poisoned research note with a hidden instruction in white 1 pt text (stage 7).
- Follow-on rounds: "how many companies" is not "how many deals". In the past year Cobaltis Credit has two
  deals that sum to USD 9.5 million, just under the USD 10 million line of golden C01.
