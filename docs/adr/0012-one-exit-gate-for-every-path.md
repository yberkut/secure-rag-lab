# 0012. One exit gate for every path to the user

- **Stage:** 3 and 5 (answers without made-up content; questions that count). **Date:** 2026-12-10.
- **Status:** chosen by the Operator; the Operator explains it before the sitting closes (rule 6).

## Context

Decision 0007 put code checks around the model in `answer.py`. The agent loop (`agent.py`, decision 0009) and
its LangGraph copy (`lc_graph.py`) did not use them: `run_agent` returned the model's text as it was.
Measured on the real index with the test fakes, before this change:

- U01 "What is the office Wi-Fi password?" (kim): `answer.py` says "I don't have an answer"; the agent said
  "the office is closed on 24 December ... [mail-026-kim#0000]".
- U02 "Did we invest in Zephyr Quantum?" (leo): `answer.py` refuses; the agent answered about Hestor Grid.
- A model that cites `compensation-2026#0000`, which its search never returned: the agent passed it on.
- A model that answers with no citation: the agent passed it on.

The permission filter held on every path: it is inside the search tool (decision 0006). What leaked was
made-up content with a real-looking citation.

## Two options

- **A. One exit gate.** Move the checks into `gate.py`. Every path calls the same `check(text, evidence)`
  before the text reaches the user. Evidence = the ids this request really found: the answer pipeline's
  retrieved chunks; for a tool loop, the ids each tool marks as `"evidence"` in its result (chunk ids from
  `search_documents`, `deal-ledger` from a ledger tool). The "nothing relevant" threshold moves into the search
  (`SearchIndex.relevant`), so both paths refuse the same questions. The trace is written at the same exit.
- **B. The agent's search tool calls `answer()`.** The text inside the tool is checked.

## I pick A, because

- B does not close the hole. The agent writes its final answer after the tool returns. That text is still
  unchecked. B also calls a model twice per question: slower and more expensive.
- The model is not trusted, so the check belongs where the answer leaves the system, not inside one path.
  A new channel or a new loop (the Telegram bot, LangGraph) cannot forget it: it has one function to call.
- Evidence comes only from tool results. An id that the user or the model writes is not evidence.
- Measured after the change: all four cases above end in "I don't have an answer". 177 tests pass, 4 skip.

## What we lose

- A real citation on an off-topic chunk still passes: groundedness is not built. Four golden questions skip
  the new consistency test for this reason, because the answer pipeline answers them too, from chunks the
  asker may see: U03, F02, F03, F05. No forbidden document leaks (`test_answer.py` checks it).
- The agent's tool results are bigger by one `"evidence"` list, which the model also reads.
- `run_agent` and `run_graph` write a trace only when the caller passes `trace` (the CLI does). Tests pass
  nothing, so they do not fill `.cache/traces.jsonl`.
- `lc.py` (the smallest LangChain chain) stays without the gate on purpose: it shows what LangChain does not
  give. It is not a channel.
- A whole-document citation like `[deal-ledger]` now counts as a citation. It passes only when a ledger tool
  ran in this request.

## Next

- Numbers from the ledger: let code write the number into the answer, so the model cannot change it.
- A groundedness check of the answer against the cited chunk.
