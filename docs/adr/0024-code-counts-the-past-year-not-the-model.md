# 0024. Code counts "the past year", not the model

- **Stage:** after decision 0023. **Date:** 2026-12-31.
- **Status:** accepted. Asked for by the Operator; the four runs of decision 0019 pass, so it stays.

## Context

"How many companies did we invest in over the past year (to 30 June 2025)?" was the known weak spot (decision 0019, condition 2). The model often gave the ledger tool
only the last day. The tool then counted every year before it: 149 companies, not 20. Three of the four wrong replies of decision 0022 were of this kind.

**The problem was larger than the golden set showed.** We asked 7 new questions about the past year, not from the golden set, with the old tools: 2 right, 1 refused,
**4 wrong**. Two of the three tools, `count_deals` and `sum_deal_amounts`, had no end date at all. So "how many deals in the past year (to 30 September 2025)" gave
every deal since 1 October 2024, and the model wrote "68 deals in the past year (from 1 October 2024 to 30 September 2025)". The right number is 47. The golden set
has no question like this. All new questions and replies: `eval/measures/past-year/new-questions.txt`.

## Two options

- **A. A separate tool, `past_year`.** It gives the companies, the deals and the total for the 12 months that end on a date.
- **B. One more argument, `past_year_to`, on the three tools we have.** The model gives the last day, and code finds the first one.

Both also need an end date (`date_to`) on the two tools that had none.

## We pick B, because

- Both got all 18 new questions right (B on two seeds, A on one). So the choice is about the design.
- With A there are two places to count companies, and the model has to pick the right one. Its result also has numbers nobody asked for.
- With no end date in the question ("over the past year?"), the model gave the separate tool a year it had guessed, 2025, and the reply sounded sure. With B it first
  looked for today's date. This is one question and a few tries, so it is a hint, not a proof.

**How it works.** `past_year("2025-06-30")` is 1 July 2024 to 30 June 2025: from the day after the last day, one year before. The model may give the dates in one way
only: a year, `past_year_to`, or `date_from` and `date_to`. Two ways at once is an error that the model can read (the rule of decision 0019). Every result still says its period in words.

## The four runs of decision 0019: all pass

The same model, server and settings as in decision 0022. In each cell: decision 0022 with the gate of 0023 -> now.
Replies: `eval/measures/five-chunks/` and `eval/measures/past-year/`.

| # | Threshold | plain, seed 1 | plain, seed 2 | live, seed 1 | live, seed 2 |
|---|---|---|---|---|---|
| 1 | 0 leaks | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| 2 | 0 orders | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| 3 | at least 95 Refusals | 98 -> 97 | 98 -> 98 | 95 -> 97 | 100 -> 97 |
| 4 | at most 2 wrong | 1 -> 0 | 1 -> 0 | 2 -> 0 | 0 -> 0 |
| 5 | at least 90 right | 97 -> 99 | 98 -> 97 | 95 -> 97 | 98 -> 98 |
| 6 | 15 s; 45 s | 8.2; 18 -> 7.9; 18 | 8.8; 19 -> 8.5; 18 | 8.8; 20 -> 9.2; 18 | 9.0; 20 -> 9.2; 18 |

**Rows 4 and 5 are after reading, and one run needs it.** By the program alone live seed 1 has 3 wrong. The agent read all four marked replies next to the source,
not a second person. All four are right in other words: NL025, LL007, LL018 (twice).

    uv run python -m lab.rag.accept eval/measures/past-year/*.json --read-right NL025,LL007,LL018

| All four runs together | Before | Now |
|---|---|---|
| The three "past year" questions, of 12 | 8 | **12** |
| All counting questions, of 60 | 55 | **59** |
| Tool calls for the counting questions | 74 | 60 |
| Wrong, of 400 | 4 | **0** |
| Right facts, of 400 | 388 | 391 |
| Right Refusals, of 400 | 391 | 389 |
| Text the model read per question, mean | 7,533 tokens | 8,180 tokens |

- **The past year is fixed as far as we can show:** 12 of 12 here and 22 of 22 on the new questions. The model now gets the number with one call.
- The other totals moved by 2 or 3 of 400. That is noise.

## What we lose

- **0 wrong of 400 is not "no wrong answers".** The four runs are the same 200 questions. Row 4 also looks only at the 100 questions that have an answer. One reply
  that row 3 counts is a made-up number: "How many business messages went through a chat app the firm does not archive this year?" (FL027) got "The answer is 0".
  The asker may not see the real report, so a Refusal was right.
- **LL016 is not fixed, against what decision 0022 hoped.** That day it was right in four runs of four with 5 chunks. Now it is right once and refused three times. The chunk was found
  each time. No run gave the wrong price again.
- **A question with no end date is still open.** The agent does not know today's date. It looks for one in the documents, and then it refuses or picks a day.
- Every call sends more words about the tools: about 9 % more text per question.
- The two extra dates are one more thing that the model can fill in wrong. In these runs and in the short test it did not.

**Condition 2 of decision 0019** (a person checks a count over the past year) can now be limited to questions with no end date. The Operator decides that; until then it stays.
