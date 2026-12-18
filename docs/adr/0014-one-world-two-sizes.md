# 0014. One world, two sizes: the main corpus is a slice of the large one

- **Stage:** step 3b (realistic test data). **Date:** 2026-12-18.
- **Status:** accepted (the Operator decided it in the grilling session of 2026-12-17). Replaces decision 0011.

## Context

Decision 0011 put a large corpus NEXT TO the main one: its own seed (20261205), its own 360 companies, its own
deals, its own LP reports, capital calls and travel policies. Two separate worlds. That was enough for the
search measure, but step 3b needs more from the large corpus:

- count questions, so a deal ledger that covers every company;
- forbidden, version, multi-hop and Injection questions, so the people, rights and secrets of the main corpus;
- the same meaning everywhere: in 0011, "capital call 3" and "the 2024 travel policy" were two different
  papers with two different answers, one in each world.

Merging the two worlds by hand would break the 38-question main golden set, its 44-deal count truth and every
lesson and test that quotes the main corpus.

## Two options

- **A. Keep two worlds.** Give the large world its own ledger, its own secrets and its own copies of the
  special documents.
- **B. One world, two sizes.** Build the world once. The main corpus is an exact slice of it; the large corpus
  is the whole world: the slice plus the large part around it.

## I pick B, because

- A company, a person, a deal or a policy means the same thing in both corpora. A number from the main corpus
  and a number from the large one speak about one fund.
- The slice costs nothing: it is built by the same code from the same seed (20261203), so the main corpus,
  `eval/golden.yaml` and its 44 deals stay byte for byte as they were. A test holds the SHA-256 of today's
  `manifest.jsonl`, `deals.json` and `people.json`.
- The secrets, rights and the poisoned note of the main corpus are in the large one too, so the new question
  types can use them.

What was built:

- `uv run python -m lab.datagen.large` (`large.py`): the slice (256 documents, as `python -m lab.datagen`
  writes them), 360 more companies with 410 deals (the main ratio: 454 deals for 398 companies), 1,544 short
  documents and 146 long documents: 1,946 documents in all. No company name or name root is used twice; the
  names of the slice and of its code names are kept out of the large part. `companies.json` lists every
  company with its slice.
- Fund papers exist once, in the slice: the LP reports, the capital calls and the travel policies. The large
  part does not write them again (0011 did), so its long policies are five kinds, not six.
- Each module draws from its own random numbers, seeded with the world seed and a fixed name, so adding one
  part does not change another.
- `part.py`: a module `large_<name>.py` with `build_part(world) -> Part` adds its own documents, files and
  questions. The question types of step 3b come in this way.
- Golden set: 25 normal and 25 long questions (it was 50 and 100). Each long pick goes to the place in the
  document with the fewest answers so far: start 8, middle 9, end 8.

## What we lose

- **The large numbers of 0011 are history.** They were measured on another corpus and another golden set; a
  new run is needed before any comparison.
- **The slice is frozen.** The main corpus must not change, so its LP reports list only its own 44 deals, and
  its ledger spreadsheet has 44 rows, while the world has 454 deals. The large corpus carries that seam.
- **Fewer search questions.** 25 normal and 25 long questions give a wider margin than 50 and 100 for the search
  measure. The 200-question set of step 3b weighs the question types evenly instead.
- **One generator for both.** A change to the slice code changes both corpora; the hash test catches it.
