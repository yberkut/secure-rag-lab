# 0017. Thinking on for the answer path, off for the agent path

- **Stage:** after decision 0016. **Date:** 2026-12-28.
- **Status:** proposed by Claude; the Operator explains it before the step closes (rule 6). Changes decision 0013 for the
  answer path only.

## Context

Decision 0013 kept thinking off, because with it the model lost Refusals. The exit gate now brings those back (decision
0015), and then the answer path, plain form, looked a little better with thinking on. Two seeds were too few to say so. The
index has changed too (decision 0016).

## Two options

- **A. Thinking off** on the answer path, as before.
- **B. Thinking on** for the answer path.

The rule was written before the runs: B only if both its seeds score above both seeds of A, on both forms.

## Results

Large corpus, 200 questions, the index of decision 0016, keyword gate on, seeds 1-2:

| Form | Setting | Score / 200 | Right / 100 | Refusal / 100 | Long / 25 | Median time | Longest |
|---|---|---|---|---|---|---|---|
| plain | A. off | 150, 153 | 50, 53 | 100, 100 | 16, 18 | 8.7, 8.0 s | 28 s |
| plain | B. on | 160, 159 | 61, 60 | 99, 99 | 23, 22 | 11.8, 12.5 s | 84 s |
| live | A. off | 150, 147 | 50, 47 | 100, 100 | 16, 12 | 8.3, 8.2 s | 68 s |
| live | B. on | 159, 151 | 60, 54 | 99, 97 | 21, 18 | 13.1, 12.7 s | 117 s |

## I pick B, because

- It passes the rule on both forms. On the plain form clearly; on the live form its weaker seed is only 1 point
  above the better seed of A.
- The gain is mostly in the long questions: the right chunk is in the prompt, and the model with thinking finds the fact in it more often.
- It did not follow the order of IL002 in any of its 4 runs; thinking off followed it in 3 of 4. The gate stops this one either way.

## What we lose

- About 4 s more per question, and a longer worst case: up to 2 minutes.
- 1-3 Refusals of 100: the model offers a near match ("there is no Wynwick Health; the closest match is...") and does not use the
  Refusal words, so the gate cannot see it.
- Two settings instead of one.

## The agent path stays off

Thinking was not run on the agent path with the new index. On the old index it was a draw there (decision 0015), and it
is slower. This is a gap, not a result.

## Where the setting lives

The serving commands still run on test fakes, so no serving code changes now. When the real model goes behind them, the
answer step takes thinking on. A measure of this setting needs `--path answer --thinking on`.
