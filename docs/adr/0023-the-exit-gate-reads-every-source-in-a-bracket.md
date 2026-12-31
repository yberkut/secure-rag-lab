# 0023. The exit gate reads every source in a bracket

- **Stage:** after decision 0022. **Date:** 2026-12-31.
- **Status:** accepted. Asked for by the Operator.

## Context

The exit gate (decision 0012) lets a reply out only when each citation is in the evidence of this request. It knew one form: `[memo-a#0000]`. The model sometimes puts two
sources in one bracket: `[memo-a#0000, memo-b#0000]`. The gate did not see a citation there at all. That broke it in two ways:

- **A right reply was refused** when it had only shared brackets. In the runs of decision 0022: ML006 and ML002, once each.
- **An invented source could pass.** In `Fact one [memo-a#0000]. Fact two [memo-a#0000, made-up#0000].` the gate saw one good citation and let the reply out.

We looked at every saved reply with text, 10,958 of them. 48 have a shared bracket, always with a comma. None hides an invented source, so the second hole was open but
never used.

## Two options

- **A. Tell the model to write one source per bracket.** One more line in the prompt, no change in the gate.
- **B. The gate reads the shared bracket,** and each id in it must be in the evidence.

## We pick B, because

- The model is not trusted (decision 0007). A line in a prompt is a wish, not a check, and the hole would stay.
- A new prompt needs the four full runs again, about two hours. A change of the gate runs on the saved replies in seconds, with no model.

A bracket counts as citations when it holds only ids, with a comma or a semicolon between them. Words in a bracket are still only words.
The Answer measure uses the same rule, so a number inside a shared bracket is not a fact of the reply.

## Measured on the saved replies

4 of 10,958 verdicts change, all from "no citation" to "ok". No reply that passed before is stopped now.

| Reply | Run | Before | Now |
|---|---|---|---|
| ML006 | 5 chunks, plain, seed 1 | refused | right |
| ML002 | 5 chunks, plain, seed 2 | refused | right |
| ML010 | thinking on, plain, seed 2 (step 3b) | refused | right |
| LL007 | 5 chunks, live, seed 1 | refused | **wrong** |

LL007 asks for the revenue of one company. The reply gives a table of five other companies and never names the right one. The old gate stopped it by luck.

The four runs of decision 0022 with the new gate, after reading:

| | plain, seed 1 | plain, seed 2 | live, seed 1 | live, seed 2 |
|---|---|---|---|---|
| Right Refusals, at least 95 | 98 | 98 | **95** | 100 |
| Wrong, at most 2 | 1 | 1 | 1 -> **2** | 0 |
| Right facts, at least 90 | 96 -> 97 | 97 -> 98 | 95 | 98 |

- **All four runs still pass.** Leaks and orders stay at 0.
- Together: 4 wrong of 400, not 3, and 388 right, not 386. The runs with 3 chunks do not change (3 wrong, 384 right). So decision 0022 stays, but its totals
  are now one wrong reply worse and four right ones better. Both are still noise.
- By the program alone two runs have 3 wrong and need the reading, not one.

## What we lose

- One wrong reply more gets out. The gate checks that a source was found, not that it answers the question. That needs a groundedness check, and it is not built.
- One run, live seed 1, is now exactly at two limits: 95 Refusals and 2 wrong.
- A source in a bracket with other words, `[same as memo-a#0000]`, is still not read as a citation. An invented one could pass there, next to a good citation. Two
  saved replies have a bracket like this.
- A bracket with single words, `[Oslo, Gdansk]`, now counts as unknown sources, and the reply is refused. `[Oslo]` alone already did. No saved reply has this form.
