# Architecture

These are C4 diagrams of the lab. They show the state on 2026-12-28.

How to read the lines:

- solid: built and tested
- dashed: works in part or is simplified
- dotted: planned, not built

How to read the shapes:

- a figure with a round head: a person
- a cylinder: a data store
- the sand-coloured box: the main one of the view
- a grey box: a system outside the lab

## 1. System context

![System context: the Fund employee, the Maintainer, the MCP client, Secure RAG Lab and the Fund documents](images/c1-context.png)

Look at who uses the lab and what it reads. The employee's two ways in, a web chat and Claude Desktop, are planned. Today the MCP client is a small test client.

## 2. Containers

![Containers of Secure RAG Lab: Web chat, Identity provider, MCP server, Answer Engine, Model server, Ingestion job, Search index and Trace log](images/c2-containers.png)

This is what answers a question. The Web chat and the Identity provider are not built. The measure has a view of its own (number 6).

## 3. Inside the Answer Engine

![Components of the Answer Engine: Agent loop, Answer pipeline, Hybrid search, Rights, Ledger tools, Exit gate and Model client, with the planned HTTP API and Mail tool](images/c3-answer-engine.png)

Both paths, the Agent loop and the Answer pipeline, leave through one Exit gate. The HTTP API and the Mail tool are not built. There is no groundedness check yet, the groups come from the test data and the commands still use a test fake instead of the real model.

## 4. How a question is answered

![Dynamic view Ask: seven numbered steps from the Fund employee through the Web chat and the Answer Engine to the Search index, the Fund documents, the Model server and the Trace log](images/flow-ask.png)

Steps 1 to 3 are planned. At step 4 the Answer Engine finds only the chunks this user may see. At step 6 only the measure uses the real model so far.

## 5. How a document gets into the index

![Dynamic view Ingest: the Maintainer starts a pass, the Ingestion job reads the Fund documents and updates the Search index](images/flow-ingest.png)

This is how a new, changed or deleted document gets into the index or out of it. Unchanged files are skipped. The Search index is JSON files today and a database is planned.

## 6. How the answers are measured

![Dynamic view Measure: the Maintainer starts a run, the Answer measure reads the Golden sets, asks the Answer Engine as each asker and saves the Saved replies](images/flow-measure.png)

One run is one path with one seed. The measure does not run on each change yet. Six thresholds say if the answers are good enough. In the last full measure the agent path did not meet one of them.

## 7. Where it runs today

![Deployment view Local: one machine with Docker, a Python environment and the folder .cache](images/deployment-local.png)

It all runs on one machine, with no cloud. The Web chat and the Identity provider are dotted because they are not built. The GPU has 6 GB, so the model runs mostly on the CPU.

## Source

The model and the views are in [docs/structurizr/workspace.dsl](structurizr/workspace.dsl). The positions are in [docs/structurizr/layout.py](structurizr/layout.py). The ready workspace with the layout is [docs/structurizr/workspace.json](structurizr/workspace.json). Structurizr Lite opens the folder `docs/structurizr`.

Two arrows are guesses about parts that are not built: from the Web chat to the Identity provider and from the HTTP API to the Agent loop. They are marked "guess" in `workspace.dsl`.
