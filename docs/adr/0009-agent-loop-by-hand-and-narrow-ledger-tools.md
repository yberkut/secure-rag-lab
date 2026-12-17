# 0009. The agent loop by hand, narrow SQL tools for counting, and frameworks only as another interface

- **Stage:** 5 and 6 (lessons 13, 14, 15). **Date:** 2026-12-04.
- **Status:** proposed by Claude; the Operator explains it before the sitting closes (rule 6).

## Context

Requirement F3: questions that count across all deals ("How much did we invest in total in 2024?") need an
exact number. Search returns the top k chunks, not all rows, so plain RAG cannot sum them. F5: one API for
every channel (web chat, Teams, MCP).

## Two options

- **A. A framework agent.** LangGraph (or LangChain `create_agent`) runs the loop; the model writes SQL or
  picks from generic tools.
- **B. Our own loop and narrow tools.** About 20 lines: ask the model, run the tool it chose, append the result,
  stop on a final answer or after `max_steps`. The ledger goes into sqlite in memory; the model gets four
  narrow tools with fixed SQL and parameters (`count_deals`, `sum_deal_amounts`, `companies`,
  `deals_per_lead_partner`) and `search_documents`. The frameworks wrap the same parts, side by side.

## I pick B, because

- Every line can be read and explained. The model only chooses a tool and its arguments; our code runs it
  with the user's rights. The model never writes SQL and never passes a user id.
- Measured (`tests/test_agent.py`): the 5 counting golden questions give the expected numbers through one tool
  call each (2 companies; USD 43.5 million; 6 deals; Ingrid Okafor, 21; 9 companies). Leo (analyst) asking for
  the 2024 total gets "I don't have an answer": the ledger tool refuses him.
- The frameworks did not need a different engine. `lc.py` wraps our `SearchIndex` as a LangChain
  `BaseRetriever`: the top k is the same list. `lc_graph.py` is the same loop as a LangGraph `StateGraph` with a
  model node, a tool node and one conditional edge; the messages are equal to the hand-made loop's.
- MCP is one more channel to `answer.answer` (`mcp_server.py`), not a new logic.

## What we lose

- No durable state, no resume after a crash, no human-in-the-loop pause: LangGraph gives these (persistence,
  interrupts); our loop does not.
- The fake model routes by fixed patterns. A real model reads the tool descriptions; how well it picks the
  tool and the arguments is not measured here.
- Narrow tools answer only the questions they were built for. A new kind of question needs a new tool.
- Over stdio the MCP server takes the user from an environment variable: a name, not a credential.
