# 0003. The test data gets five long, look-alike documents and eight "long" golden questions

- **Stage:** 2. **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

The 251 old documents are short: 27,886 tokens in total, median about 95 tokens. Only `deal-ledger` was
longer than one chunk of 510 tokens. So almost every document was one chunk, and changes to chunking,
context and neighbour expansion could not show anything on the golden set.

## Two options

- **A. Keep the data.** Show chunking and context only on hand-made examples in tests.
- **B. Add a few long documents to the generator**, with real structure and with traps, and golden
  questions whose answer sits in the middle of them.

## I pick B, because

- A lesson must show the change on the measure (rule 3), not only in a unit test.
- Five documents of about 3,200 to 3,400 tokens each (`src/lab/datagen/long_docs.py`): two investment
  committee memos (Talvik Robotics, Brisen Analytics), two travel policies (2024, 2026), one committee
  meeting transcript. The pairs share one template; only the numbers differ. A chunk from the middle says
  "the Company" or "this policy", never the name or the year.
- Eight golden questions of type `long` (L01 to L08) name the expected document AND the section.
  `evaluate.py` checks the chunk that holds the answer text, not only the document.
- No random numbers in the new text, and new document kinds: the old 251 documents and the old 30 golden
  questions stay the same, byte for byte.

## What we lose

- The normal numbers held (15/14/15 in the top 5), but only just: N14 "client dinner" is at place 5 for
  vector search, behind "7. Meals while travelling" of the travel policies (close meaning). Its place
  before the long documents was not recorded.
- Two words in the new boilerplate stole old keyword hits at first ("need ... before", and "I" in the
  meeting). I rephrased them. That is tuning the data to the questions; a real corpus would not let me.
- The traps are made on purpose to show context. Real documents are less tidy; the gain there is
  probably smaller.
- Five long documents are not "long documents" in a real company (hundreds of pages). Linear scaling in
  `cost.py` is an assumption.
