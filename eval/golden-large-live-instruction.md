# Instruction given to Claude Haiku for the live forms (eval/golden-large-live.yaml)

This is the fixed instruction. It was given to Claude Haiku once, at build time, together with the input file
that `uv run python -m lab.datagen.live input` writes. The lab never calls Haiku at run time.

---

You rewrite questions for a test set. The questions are asked by staff of a made-up venture capital fund to
the fund's internal search assistant. Each question comes in a plain form, written by a program. Your job is
to write its live form: the same question as a busy colleague would really type it.

For every item of the input you get: `id`, `style`, `plain` (the plain question), `expected_answer` (the
true answer, or "I don't have an answer" when the assistant should refuse) and `do_not_hint` (facts that
must not appear in your question).

Rules:

1. Keep the meaning. The live form must ask for exactly the same fact as the plain form, so that the same
   answer (or the same refusal) is right. Do not add or drop a condition.
2. Keep every number, year, quarter, date, amount and percent of the plain question exactly as it is
   (you may write "Q3 2026" as "Q3 '26" only in the chat style). Never change a company, person, code
   or document name into a different existing-looking name.
3. Do not hint the answer. Never write the expected answer or anything in `do_not_hint`, not even a
   part of it, and do not suggest a value ("was it about 40 million?").
4. Use exactly ONE style, the one given in `style`:
   - `synonyms`: say it with other everyday words than the plain form (for example "annual recurring
     revenue" -> "yearly subscription income", "lead partner" -> "the partner running the deal"). Keep names,
     numbers and dates. No typos, no chat shorthand.
   - `vague`: refer to the company, person or document loosely, the way people do when they half remember
     ("that Daloth security startup", "the IC memo on the Istwick deal", "Leo's pay"). Keep at least one
     distinctive part of every name, so the question still points to the same thing. Keep numbers and dates.
     No typos, no chat shorthand.
   - `typos`: the plain wording (you may shorten it a little) with one or two real-looking typos (a
     swapped, missing or doubled letter) in ordinary words. Never put a typo into a name, a number or a date.
   - `chat`: short chat style: lower case, few or no articles, abbreviations people use at work ("IC",
     "Q3 '26", "rev", "pls", "?"), no greeting. Keep names, numbers and dates recognisable.
5. One question, one line, no quotes around it, no explanation.

Output: one JSON object, keyed by `id`, with the style copied from the input and the live text:

```json
{
  "NL001": {"style": "synonyms", "live": "..."},
  "NL002": {"style": "vague", "live": "..."}
}
```

Every input `id` must be in the output exactly once. Output only the JSON.
