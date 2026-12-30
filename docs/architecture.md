# Architecture

These are C4 diagrams of the lab. They show the state on 2026-12-30.

How to read the colours:

- blue: a system (Secure RAG Lab itself)
- sand: a container (a part that runs or a data store)
- green: a component (a part of the code inside a container)
- grey: a system outside the lab

A frame around boxes has the colour of its level too. A blue frame is the system and a sand frame is a container opened up. The white frames in picture number 7 are places where things run.

How to read the state (the line and the strength of the colour):

- solid line, full colour: built and tested
- dashed line, pale colour: works in part or is simplified
- dotted line, white box: planned, not built
- dotted arrow: planned too

How to read the shapes:

- a pink figure with a round head: a person
- a cylinder: a data store

## 1. System context

![System context: the Fund employee, the Maintainer, the MCP client, Secure RAG Lab and the Fund documents](images/c1-context.png)

Look at who uses the lab and what it reads. The employee's two ways in, a web chat and Claude Desktop, are planned. Today the MCP client is a small test client.

## 2. Containers

![Containers of Secure RAG Lab: Web chat, Identity provider, MCP server, Answer Engine, Model server, Ingestion job, Search index and Trace log](images/c2-containers.png)

This is what answers a question. The Web chat and the Identity provider are not built. The measure has a view of its own (number 6). One line is not drawn here: the Answer Engine starts an ingestion pass before it opens the index. Picture number 5 shows it.

## 3. Inside the Answer Engine

![Components of the Answer Engine: Agent loop, Answer pipeline, Hybrid search, Rights, Ledger tools, Exit gate and Model client, with the planned HTTP API and Mail tool](images/c3-answer-engine.png)

Both paths, the Agent loop and the Answer pipeline, leave through one Exit gate. The gate lets an answer out only with real sources. A reply that holds the words of the Refusal becomes the Refusal alone, and a reply with an outside address does not pass ([decision 0015](adr/0015-the-exit-gate-makes-the-refusal-steady.md)). The Ledger tools ask Rights before they read the ledger. The HTTP API and the Mail tool are not built. There is no groundedness check yet, the groups come from the test data and the commands still use a test fake instead of the real model.

## 4. How a question is answered

![Dynamic view Ask: seven numbered steps from the Fund employee through the Web chat and the Answer Engine to the Search index, the Fund documents, the Model server and the Trace log](images/flow-ask.png)

Steps 1 to 3 are planned. At step 4 the Answer Engine finds only the chunks this user may see. At step 6 only the measure uses the real model so far.

## 5. How a document gets into the index

![Dynamic view Ingest: the Maintainer or the Answer Engine starts a pass, the Ingestion job reads the Fund documents and updates the Search index](images/flow-ingest.png)

This is how a new, changed or deleted document gets into the index or out of it. A pass starts in two ways, and both are step 1: the Maintainer runs it by hand, or the Answer Engine starts one before it opens the index ([decision 0018](adr/0018-the-search-takes-the-user-and-the-corpus-opens-one-way.md)). Unchanged files are skipped. The Search index is JSON files today and a database is planned.

## 6. How the answers are measured

![Dynamic view Measure: the Maintainer starts a run, the Answer measure reads the Golden sets, asks the Answer Engine as each asker and saves the Saved replies](images/flow-measure.png)

One run is one path with one seed. The measure does not run on each change yet. Six thresholds say if the answers are good enough. In the measure of [decision 0019](adr/0019-when-the-system-is-good-enough.md) the agent path met all six in each of its four runs. The verdict is yes, on conditions.

## 7. Where it runs today

![Deployment view Local: one machine with Docker, a Python environment and the folder .cache](images/deployment-local.png)

It all runs on one machine, with no cloud. [Decision 0020](adr/0020-where-to-run-it.md) keeps it there, and compares four places where a real fund could run it. The Web chat and the Identity provider are dotted because they are not built. The GPU has 6 GB, so the model runs mostly on the CPU.

## 8. How the rights filter the search

![Dynamic view FilteredSearch: the Answer pipeline passes the question and the user to Hybrid search, which asks Rights what this user may see and then counts, scores and ranks only that in the Search index](images/flow-filtered-search.png)

The rights come before the ranking. A hidden chunk gets no score and no place, and it is not in the count of words that BM25 uses. The reason is in [decision 0006](adr/0006-permission-filter-inside-the-search.md).

## Source

The model and the views are in [docs/structurizr/workspace.dsl](structurizr/workspace.dsl). The positions are in [docs/structurizr/layout.py](structurizr/layout.py). The ready workspace with the layout is [docs/structurizr/workspace.json](structurizr/workspace.json). Structurizr Lite opens the folder `docs/structurizr`.

Two arrows are guesses about parts that are not built: from the Web chat to the Identity provider and from the HTTP API to the Agent loop. They are marked "guess" in `workspace.dsl`.
