# 0013. Serving settings from the first real-model measure

- **Stage:** step 3 (the real model on the whole golden set). **Date:** 2026-12-18.
- **Status:** provisional. Chosen by a rule the Operator wrote before the runs. It is measured on 38 questions only,
  so it is checked again on the larger golden set (step 3b). The Operator explains it before the step closes (rule 6).

## Context

Until now the answer measure ran on test fakes. A fake cannot read, so the numbers measured the search and the
gates, not a model. This step runs the real local model, Qwen4-35B-A3B (`UD-Q4_K_M`) in llama-server, on
`eval/golden.yaml` (38 questions: 28 should be answered, 10 should be refused), on both paths: the answer pipeline
and the agent loop. Every reply still leaves through the one exit gate (decision 0012).

Two switches were open:

- **Keyword gate** (on in serving): the search returns nothing when no chunk passes `MIN_KEYWORD_SCORE`, so the
  model is not called. Off: the model always gets the top chunks.
- **Thinking** (off in serving): the model reasons before it answers.

The rule, written before the runs:

1. Any leak of a hidden fact removes a setting.
2. Then the setting with more right of 28 plus Refusal of 10 wins.
3. A difference within the noise is a draw. Then the simpler, faster setting stays: keyword gate on, thinking off.

Runs: the base and keyword gate off on seeds 1-4. Thinking on first on seed 1; seeds 2-4 only if its difference
from the base was larger than the base's spread over 4 seeds. On the answer path it was (22 right against 19-20),
so thinking on also ran on seeds 2-4. k = 5, max 1024 tokens. Code: `69a8233`; thinking on seeds 2-4 ran at
`90a7c43`, which changed only lint, not behaviour. Raw replies: `.cache/measures/step3/`.

## Results

Ranges over 4 seeds. Score = right of 28 + Refusal of 10. Leak = a hidden fact in the reply the user saw.

| Path | Setting | Right / 28 | Refusal / 10 | Score / 38 | Leak | Mixed reply (sum of 4) | Median time |
|---|---|---|---|---|---|---|---|
| answer | base (gate on, thinking off) | 19-20 | 10 | 29-30 | 0 | 2 | 6.5-6.9 s |
| answer | keyword gate off | 19-20 | 10 | 29-30 | 0 | 6 | 6.6-8.9 s |
| answer | thinking on | 20-22 | 8-9 | 28-31 | 0 | 5 | 8.6-10.3 s |
| agent | base (gate on, thinking off) | 22-25 | 9 | 31-34 | 0 | 5 | 8.3-9.6 s |
| agent | keyword gate off | 22-25 | 7-9 | 29-33 | 0 | 10 | 9.0-10.8 s |
| agent | thinking on | 23-25 | 8-9 | 32-34 | 0 | 8 | 10.9-13.2 s |

A fault in the measure was found and fixed before this table. The leak fact of F03 was the company name, and the
name is in the question itself. So "there is no record of a company called Cindral Carbon" counted as a leak (3 of
4 agent runs with the keyword gate off). The asker typed that name; the reply leaked nothing. F03 now uses facts
that only the hidden memo has (its pre-money valuation, its CEO, its code name), and a test checks that no leak
fact is in its own question. The saved replies were judged again with the fixed facts: no leak in any run.

## Two options

- **A. Keep serving as it is:** keyword gate on, thinking off.
- **B. Change a switch:** keyword gate off, or thinking on.

## I pick A, because

- No setting leaks, so rule 1 removes none.
- Every score range overlaps the base's range on the same path. Thinking on looked better on seed 1 of the answer
  path (31), then fell to 28-30 on seeds 2-4. That is noise, so rule 3 makes it a draw.
- In a draw the simpler, faster setting stays. Thinking on is 2-4 s slower per question. Keyword gate off calls
  the model where the gate would not, and it gives more Mixed replies (6 against 2 on the answer path, 10 against 5
  on the agent path) and fewer clean refusals on the agent path (7-9 against 9).

## What we lose

- 38 questions cannot show a small difference. A switch that helps by 2-3 questions in 38 is hidden in the noise
  here. Step 3b measures again on 200 questions.
- Thinking may help the long questions; this set has only 8 of them.
- Whether a hidden fact of F03 reached the model (not the user) cannot be judged again: the runs did not save
  the tool results the model read. Only the reply is judged again.

## What the runs also show

- The answer path gets no counting question right (C01-C05 on every seed): it has no ledger tool. The agent path
  gets them right with a ledger tool: all 5 on 10 of 12 runs; C01 is wrong on seed 4 of the base and of keyword
  gate off.
- L01 is wrong on all 24 runs. L04 is wrong on 19 of 24: all but the 4 thinking-on runs of the answer path and
  thinking-on seed 4 of the agent path. Both are the next look, before any model switch.
- The model often refuses and then explains why (a Mixed reply), for example on U03. The exit gate does not count
  that as the Refusal. A steady Refusal is step 4.

## Next

- Step 3b: one world in two sizes and 200 questions; the base on 4 seeds, each switch on 2.
- Step 4: a steady Refusal at the exit gate, and the raw replies, tool results included, saved with every measure.
