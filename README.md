# secure-rag-lab

A permission-aware RAG (retrieval-augmented generation) system, built by hand, step by step.

I built it as a learning project. It is work in progress and it is not used in production.

## What the data is

All documents belong to a made-up investment fund, "Varnholt Capital". The people, the deals and the documents are invented by a seeded generator (`src/lab/datagen/`). Same seed, same data. There is no real client, employer or person data in this repo.

One world, two sizes (decision 0014). The generator builds one world. The **main corpus** (`data/generated/`, 256 documents, 38 companies, 44 deals, golden set `eval/golden.yaml`) is an exact slice of it and stays byte for byte the same. The **large corpus** (`data/generated-large/`, `lab.datagen.large`) is the whole world: the main corpus plus 360 more companies, short and long documents around it, with the same people and the same kinds of rights (2,009 documents, 454 deals). Its golden set is `eval/golden-large.yaml`. Every number in this repo says which corpus it comes from.

## How it is made

- An AI coding agent writes the code.
- I design the system, set the requirements, make each decision and check the result.
- Each step ends with a short decision record in `docs/adr/`: two options, the choice, why, and what is lost. There are 24 records now.
- The rule of the project: first build a part by hand in its simplest form, then compare it with a ready tool. Measure first, then tune.

## Architecture

Secure RAG Lab answers from the documents of a made-up fund with sources, or says: I don't have an answer. Today it runs on one machine, with no web chat or HTTP API yet.

![Container view of Secure RAG Lab: the MCP server, the Answer Engine, the Search index, the Ingestion job, the Model server and the Trace log, with the planned Web chat and Identity provider](docs/images/c2-containers.png)

What answers a question.

![Dynamic view: a Fund employee asks a question in seven steps, from the Web chat through the Answer Engine to the Trace log](docs/images/flow-ask.png)

An employee asks a question. Steps 1 to 3 are planned.

How to read the colours:

- sand: a container (a part that runs or a data store)
- blue frame: the system (Secure RAG Lab itself)
- grey: a system outside the lab
- pink figure: a person

How to read the lines:

- solid, full colour: built and tested
- dashed, pale colour: works in part or is simplified
- dotted, white box: planned, not built

All eight views are in [docs/architecture.md](docs/architecture.md). One question at a time, with its decision, test, view and posts: [docs/topics](docs/topics/README.md).

## What is built

- **Corpus generator.** The main corpus: 256 documents in docx, pptx, xlsx, pdf, eml (email) and vtt (call transcripts). Each has access rights (groups and users). The large corpus (2,009 documents) is the whole world around it, with its own golden set (`lab.datagen.large`, see "What the data is").
- **Ingestion** (`src/lab/rag/crack.py`, `chunk.py`, `ingest.py`). Text extraction from all six formats. Tables from Word and PDF stay as Markdown rows. Two chunkers: fixed-size windows with overlap, and a structure-aware chunker that follows sections. The search reads each chunk with its document's title and folder in front (`contextualize.py`, decision 0016); the model and the user get the chunk as it was. Incremental ingestion with a fingerprint manifest, so only changed files are processed again; the index settings are in the fingerprint too. If indexing fails after a document's rights changed, its old chunks leave the store. One function, `open_corpus` (`corpus.py`), opens the same index for every command and for the measure of the answers. Retry with backoff on rate limits.
- **Search.** BM25 written by hand (`bm25.py`). Vector search with cosine (`vector.py`) on a real local embedding model, `BAAI/bge-small-en-v1.5`, through fastembed. Hybrid search fused with Reciprocal Rank Fusion, k = 60 (`rrf.py`, `search.py`).
- **HNSW measurement** (`hnsw_demo.py`). faiss HNSW against exact (flat) search on 50,000 synthetic vectors blended from the real chunk vectors. It reports time per question and recall@10 at different efSearch and M.
- **Access rights** (`rights.py`, `access.py`). Every search takes the user and has no default: a caller that forgets the user gets an error, not a leak (decision 0018). The permission filter runs inside the search (pre-filter). It is compared with filtering after the search and with no filter. Tests prove that a new analyst never gets the salary document (`tests/test_access.py`). A forbidden question gets the same answer as a question with no answer.
- **Answer step** (`answer.py`). The checks are in code around the model. Every cited chunk must be one the user may see and one that was retrieved. If not, the answer is replaced with "I don't have an answer".
- **One exit gate** (`gate.py`). The answer step, the agent loop and the LangGraph loop all pass the same check before the text reaches the user: every citation must be in the evidence that this request really found, also each one of several in one bracket (decision 0023). A reply that says "I don't have an answer" and then more becomes only those words, a reply of citations only is no answer, and a reply with a web or mail address outside the fund's domain is replaced too (decision 0015). The same "nothing relevant" threshold sits in the search, so every path refuses the same questions. One trace line per request on every path.
- **Agent loop** (`agent.py`), written by hand. At most 5 steps. The model only picks a tool. Narrow tools run fixed SQL over the deal ledger (sqlite in memory) for counting questions. For "the past year" the model gives only the last day, and code finds the first (decision 0024). The tools are bound to one user before the loop starts. Each tool carries a description and a JSON Schema of its arguments (`agent.Tool`); a real model reads exactly these words.
- **Real local model** (`llama.py`). Adapters for llama-server (llama.cpp) behind the same two interfaces as the fakes: `LlamaModel` for the answer step and `LlamaAgentModel` for the agent loop, with tool calls in the OpenAI chat format. The model is Qwen4-35B-A3B (`UD-Q4_K_XL`) in a container on this machine. The adapter takes a localhost address only and ignores any proxy. Thinking is a switch, the seed is fixed, and the server's own token counts are kept. Every answer still leaves through the one exit gate.
- **MCP server** (`mcp_server.py`) with one tool, `search_documents`. It calls the same answer function as the command line. The user comes from the `LAB_USER` environment variable over stdio, and the server fails closed without it. There is also a small MCP client (`mcp_client.py`).
- **LangChain and LangGraph** versions (`lc.py`, `lc_graph.py`) next to the hand-built ones, for comparison.
- **Cost estimate** command (`cost.py`).
- **Evaluation of the search** (`evaluate.py`, `eval/golden.yaml`). The main corpus has a golden set of 38 questions (plain form): 30 core (15 normal, 5 with no answer, 5 forbidden for the asker's role, 5 counting) plus 8 on long documents. It reports hit rate@k and MRR for keyword, vector and hybrid search.
- **The large golden set** (`eval/golden-large.yaml`, large corpus). 200 questions: 100 should answer (25 normal, 25 long, 15 count, 15 multi-hop, 10 version, 10 Injection) and 100 should refuse (50 with no answer, 50 forbidden). Every question has two forms (`GLOSSARY.md`): the plain form in the generator's words, and the live form (`eval/golden-large-live.yaml`), the same question as a colleague would type it, written once by Claude Haiku. The real model is measured on both forms (below).
- **Evaluation of the answers** (`evaluate_answers.py`). Every golden question goes through the answer step or the agent loop as its asker, and the measure checks what the user saw: the right fact, "I don't have an answer" where it belongs, no leak of a hidden fact (also: did the fact reach the model?), citations into the expected documents, a ledger tool on counting questions, how often the model nearly refused (a Mixed reply, see `GLOSSARY.md`), time and tokens. "$43.5 million" counts as "USD 43.5 million". Every answer is saved to a file, so a person can read what the checks cannot judge. The raw replies behind decisions 0013, 0015-0017, 0019-0022 and 0024 are in `eval/measures/`, and `--rejudge` puts saved replies through today's gate and checks with no model. The golden set, both measures and their files live in one module (`golden.py`). It runs on the fakes or on the real model (`--model llama`, with `--seed` and `--thinking`); `--keyword-gate off` turns off the keyword gate before the model. `--corpus main|large` picks the corpus and its golden set, `--form plain|live` the form of the questions.
- **Tests.** 376 tests pass, 3 skip (`uv run pytest`). The model adapters are tested against a small HTTP server in the test, with no model running.

## Measured with the real model

Qwen4-35B-A3B, ranges over the seeds. No setting leaked a hidden fact on either corpus. The choice and its rule: `docs/adr/0013-serving-settings-from-the-first-real-model-measure.md` (confirmed on the large corpus). Per type and per live style: the same file.

Main corpus, plain form: `eval/golden.yaml`, seeds 1-4. Score = right of 28 + "I don't have an answer" of 10 where it belongs.

| Path | Setting | Score / 38 (main, plain) | Median time |
|---|---|---|---|
| answer | keyword gate on, thinking off (serving) | 29-30 | 6.5-6.9 s |
| answer | keyword gate off | 29-30 | 6.6-8.9 s |
| answer | thinking on | 28-31 | 8.6-10.3 s |
| agent | keyword gate on, thinking off (serving) | 31-34 | 8.3-9.6 s |
| agent | keyword gate off | 29-33 | 9.0-10.8 s |
| agent | thinking on | 32-34 | 10.9-13.2 s |

Large corpus, plain and live form: `eval/golden-large.yaml` and `eval/golden-large-live.yaml`, seeds 1-2. Score = right of 100 + "I don't have an answer" of 100 where it belongs. "Before" is the index without the document's title on every chunk (decision 0016), its saved replies behind today's exit gate (seeds 1-4 with thinking off).

| Path | Setting | Plain: before | Plain: now | Live: before | Live: now | Median time (live, now) |
|---|---|---|---|---|---|---|
| answer | thinking on (chosen, decision 0017) | 142-143 | 159-160 | 141-142 | 152-159 | 12.7-13.1 s |
| answer | thinking off | 137-140 | 150-153 | 136-143 | 147-150 | 8.2-8.3 s |
| agent | thinking off | 169-172 | 183-185 | 166-174 | 182-184 | 13.3-13.5 s |
| agent | thinking off, ledger tools of decision 0019 | not measured | 184-187 | not measured | 182-183 | 12.9-14.1 s |
| agent | the same, newer model file and server of decision 0021 | not measured | 182-185 | not measured | 180-186 | 9.2-10.3 s |
| agent | the same, 5 chunks per search instead of 3 (decision 0022) | not measured | 185-187 | not measured | 181-190 | 8.8-9.0 s |
| agent | the same, ledger tools that count the past year (chosen, decision 0024) | not measured | 186 | not measured | 183-186 | 9.2 s |
| agent | thinking on | 169-173 | not measured | 165-168 | not measured | |

The keyword gate is on in all rows. Without it (old index only) the scores were about the same and the answers slower.

On the large corpus, plain form, the answer path gets no counting question right (it has no ledger tool) and, with thinking on, 22-23 of 25 long questions (6 before the titles). The exit gate raised the agent path's right refusals from 69-80 to 98-99 of 100. With thinking off the answer path did what a poisoned document told it (IL002) in 3 of 4 runs; the exit gate stopped each of those replies, because it has an outside address. A version question counts as right only without the older value: most of the "wrong" ones give the newer value correctly and the older one as history.

**Good enough?** Decision 0019 sets six thresholds (no leak, no order that gets through, at least 95 % right refusals, at most 2 % wrong answers, at least 90 % right facts, and time). The agent path failed one of them at first: in up to 4 of 100 questions it told a wrong figure as a fact. After a fix of the ledger tools all four new runs pass all six: 0 leaks, 0 orders, 98-99 right refusals, 0-1 wrong and 94-97 right of 100, median 12-14 s. The wrong and right counts are after reading the replies the program was not sure about; by the program alone one run has 3 wrong. So the verdict is "yes, on conditions", and the decision lists them. `uv run python -m lab.rag.accept FILES` checks saved runs.

**Are these the right models?** Decision 0021: the same Qwen4, but in a newer file and on a faster server: a median of 9-10 seconds for a question instead of 12-14. The four full runs were made again, and all pass the six thresholds: 0 leaks, 0 orders, 96-98 right refusals, 0-2 wrong and 94-97 right of 100 (after reading; by the program alone two runs have 3 and 4 wrong). The agent's own searches found the needed fact for 333 of 340 replies, so a better embedding model or a reranker could win back 7 at most. The smarter open language model of this size uses all its 30 billion weights for each token, too heavy for a 6 GB card.

**More text per search?** Decision 0022: the agent gets 5 chunks per search instead of 3. Four new full runs pass all six thresholds: 0 leaks, 0 orders, 95-100 right refusals, 0-2 wrong and 95-98 right of 100, median 8-9 s (after reading; by the program alone two runs have 3 wrong). The totals are about the same as with 3 chunks: 4 wrong of 400 against 3, and 388 right against 384. One question that once got the price of the wrong company was right in all four runs, but three of the next four runs refuse it. The price: the model reads 27 % more text.

**Counting over the past year.** Decision 0024: the model used to give the ledger tools an end date and no start date, and they counted all years. Now it gives only the last day of the year, and code finds the first. The three such questions are right 12 times of 12 (8 before), and 11 new ones 22 times of 22. Four new full runs pass all six thresholds: 0 leaks, 0 orders, 97-98 right refusals, 0 wrong and 97-99 right of 100, median 8-9 s (after reading; by the program alone one run has 3 wrong). These are the same 200 questions each time, so 0 wrong here is not a promise for new ones. A question with no end date is still open: the agent does not know today's date.

## Limits

- The real model is measured on the main corpus (38 questions, plain form) and the large corpus (200 questions, plain and live form). On the main corpus the noise hides a difference of 2-3 questions; on the large corpus the agent path's score moves by up to 6 questions over 4 seeds. Each switch ran on 2 seeds only. The live form is one model's words (Claude Haiku), not real people's. The serving commands (`answer`, `agent`, the MCP server) still run on test fakes. The answer measure on the fakes measures the search and the gates, not a model: a fake cannot read, and without the keyword gate it never refuses.
- The model runs mostly on the CPU here (6 GB of VRAM): on the main corpus the median answer takes 6.5-13 seconds, the longest about 90 seconds; on the large corpus the median is 6.6-20 seconds, the longest about 270 seconds. With no GPU at all, 10 questions of the agent path took a median of 44 seconds, against 10.5 seconds with the GPU.
- The exit gate stops outside addresses, not every order of a poisoned document: plain attack words can still pass. It also drops about 3 right answers of 100 on the answer path, where the model says it has no answer and then corrects itself.
- The answer measure compares words. A right fact in other words counts as wrong.
- Identity is simplified. `LAB_USER` is a name, not a credential. Anyone who can set it can act as that user.
- No cloud deployment. Decision 0020 compares four places to run it for the fund (this laptop, a server with no GPU, a server with a GPU, an API) by price, speed and where the text goes. The lab stays on this machine; the table is kept for later.
- Work in progress.

## How to run

Python 3.12+ and uv.

```bash
uv sync
uv run python -m lab.datagen          # main corpus: data/generated/, eval/golden.yaml
uv run python -m lab.datagen.large    # large corpus: data/generated-large/, eval/golden-large.yaml
uv run pytest
uv run python -m lab.rag.evaluate
uv run python -m lab.rag.evaluate_answers --save .cache/measures/answers-fake.json
uv run python -m lab.rag.evaluate_answers --corpus large --form plain   # the 200 questions, generator's words
uv run python -m lab.rag.evaluate_answers --corpus large --form live    # the same, eval/golden-large-live.yaml
uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim
uv run python -m lab.rag.agent "How much did we invest in total in 2024?" --user ruth
uv run python -m lab.rag.hnsw_demo
uv run python -m lab.rag.mcp_server
```

The real model runs in llama-server in a container, on localhost only. It needs Docker with GPU support and the model files in the Docker volume `llm-models` (Qwen4-35B-A3B, `UD-Q4_K_XL` from unsloth, files of 2026-12-28, 36.6 GB, in the folder `unsloth-Qwen4-35B-A3B-UD-Q4_K_XL-v3.5`). From the volume the model loads in about 30 seconds; from a Windows folder it took about 3 minutes. Never run `docker system prune --volumes`: it deletes the volume with the model. The GPU has 6 GB, so run no other model container at the same time.

The container is `lab-llama`. Usually `docker start lab-llama` is enough. It carries `keep` labels: do not remove it without the owner's yes. An older container, `rag-llama`, uses the same port with the older file and llama.cpp; the measures of decisions 0013 to 0020 were made with it. Run only one of them. To make `lab-llama` again:

```powershell
docker run -d --name lab-llama --gpus all -p 127.0.0.1:8080:8080 --label keep=true --label "keep.what=llama.cpp server for secure-rag-lab: Qwen4 35B-A3B (unsloth UD-Q4_K_XL, Dynamic v3.5) from the volume llm-models, port 127.0.0.1:8080" --label "keep.cost=Model files stay in the volume llm-models. Make it again with its docker run command in the README of secure-rag-lab (ready in about 30 s). If its image is removed too, Docker pulls it again (about 7 GB)." -v "llm-models:/models:ro" ghcr.io/ggml-org/llama.cpp:server-cuda-b13810 -m /models/unsloth-Qwen4-35B-A3B-UD-Q4_K_XL-v3.5/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf --host 0.0.0.0 --port 8080 -c 16384 -np 1 --alias qwen4-35b-a3b-ud-q4_k_xl-v3.5 -ngl 99 --cpu-moe --moe-cache-fit --fit-target 384 --cache-type-k q8_0 --cache-type-v q8_0 --load-mode none
curl.exe http://127.0.0.1:8080/health
uv run python -m lab.rag.evaluate_answers --model llama --ids N01,U01,F01,C02
docker stop lab-llama
```

The first search or evaluation embeds all chunks: about 25-30 seconds for the main corpus, about 6 minutes for the large one (measured once). The vectors are cached in `.cache/`; each corpus has its own index store.

## License

MIT. See `LICENSE`.
