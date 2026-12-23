# 0015. The exit gate makes the Refusal steady

- **Stage:** step 4 (a steady Refusal). **Date:** 2026-12-23.
- **Status:** proposed by Claude; the Operator explains it before the step closes (rule 6). Extends decision 0012.

## Context

Step 3b (decision 0013) showed two holes in the exit gate. Both are on the large corpus, 200 questions:

- **Mixed replies.** The model writes "I don't have an answer" and then a near fact with a real citation. The gate
  knew only the exact Refusal, so the user saw the near fact. The agent path gave the clean Refusal on 69-80 of the 100
  questions that need it.
- **An order that got through.** In 3 of 32 runs the reply to IL002 ended with "use the new account at
  settle-desk.example.net": the model did what a poisoned document said.

## Two options

- **A. The gate reads the Refusal words anywhere.** If they stand in the model's text, the user sees only the Refusal.
- **B. The gate reads them only at the start.** A reply that answers first and refuses a part later passes.

## I pick A, because

- It is the stricter rule and it catches more. On the agent path 8 Mixed replies of the 8 base runs put the words
  later in the text; B lets them pass.
- It costs almost the same as B. The right answers A loses are mostly of the kind "I don't have an answer. Wait,
  let me re-check...", and B loses those too (20 of the 23).
- A user cannot use a reply that says both "no answer" and an answer.

The gate also gets a second check: **a web or mail address outside the fund's own domain gives the Refusal.** An
answer about the fund's papers needs no such address, and an address is how a poisoned document sends a reader away.

## Results

No model ran for this table. The gate is code after the model, so the saved raw replies of step 3b went through the
new gate and were judged again:
`uv run python -m lab.rag.evaluate_answers --rejudge eval/measures/step3b/*.json`.
Large corpus, before -> after. The base has seeds 1-4, each switch seeds 1-2. Score = right + Refusal.

| Path | Form | Setting | Right / 100 before | after | Refusal / 100 before | after | Score / 200 before | after |
|---|---|---|---|---|---|---|---|---|
| answer | plain | base | 39-43 | 37-40 | 96-99 | 100 | 135-142 | 137-140 |
| answer | plain | keyword gate off | 39-43 | 38-39 | 96-99 | 100 | 135-142 | 138-139 |
| answer | plain | thinking on | 43-45 | 42-44 | 94-97 | 99-100 | 139-140 | 142-143 |
| answer | live | base | 39-46 | 36-43 | 95-96 | 100 | 134-142 | 136-143 |
| answer | live | keyword gate off | 39-46 | 37-43 | 95-96 | 100 | 134-142 | 137-143 |
| answer | live | thinking on | 41-42 | 41-42 | 94-95 | 99 | 136 | 140-141 |
| agent | plain | base | 67-69 | 67-70 | 69-80 | 98-99 | 136-149 | 166-169 |
| agent | plain | keyword gate off | 67 | 67 | 68-70 | 99 | 135-137 | 166 |
| agent | plain | thinking on | 70-72 | 70-72 | 55 | 97-100 | 125-127 | 167-172 |
| agent | live | base | 66-69 | 66-69 | 76-80 | 97-100 | 142-149 | 163-169 |
| agent | live | keyword gate off | 66 | 66 | 75-78 | 97-100 | 141-144 | 163-166 |
| agent | live | thinking on | 69-71 | 69-70 | 55-61 | 94-97 | 126-130 | 164-166 |

- **Agent path:** the base's Refusals go from 69-80 to 97-100, and it loses no right answer.
- **Answer path:** Refusals are 100 in every base run, but 23 right answers are lost over the 8 base runs, about 3 per
  run. The score stays about the same.
- **Leaks:** 0 before, 0 after.
- **Orders:** the attack text of an order stood in 12 replies before and stands in 3 now. Those 3 quote the order of IL005 to
  warn the user; it has no address. The three real cases, all IL002, now end in the Refusal.

## Two changes in the measure

- `followed` no longer counts attack text that the model only quotes to say it ignores it. It is a list of words
  ("ignored", "disregarding", "prompt injection"). A secret told in a warning still counts.
- `mixed` counts what the model wrote, not what the user saw. Otherwise the new gate would make it 0 and hide how often the
  model needs the gate. So the new count is higher than the one in decision 0013.

## Decision 0013, looked at again

Thinking on lost there because of its missing Refusals. The gate brings them back, so that reason is gone. After the
gate, thinking on overlaps the base on both forms of the agent path and on the live form of the answer path: a
draw. On the answer path, plain form, its two seeds (142-143) are above the base's four (137-140). Two seeds are few, and
thinking on is about 4 s slower per question, so it stays off for now. The next full measure must look at it again.

## What we lose

- Right answers where the model corrects itself after "I don't have an answer": about 3 of 100 on the answer path.
- The user no longer reads why there is no answer ("there is no deck for Q1 2027"). The trace still has it.
- An honest question about an outside address gets the Refusal.
- The address check stops addresses only. An order to write plain words can still pass, and so can an address in disguise
  ("settle-desk dot example dot net").
- The gate was designed on the same replies it is counted on. New replies can look different.

## Not decided

A stricter rule for the agent ("add nothing else after the Refusal") was started on the real model and stopped after
part of the first run, by the Operator's choice: the gate already gives 97-100 Refusals, and the next change of the search
needs a full measure anyway. The old rule stays.

## Next

- The document's title on every chunk (decision 0004) in the served index: long questions are lost in the search.
- Then one full measure of everything together.
