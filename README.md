# secure-rag-lab

A permission-aware RAG (retrieval-augmented generation) system, built by hand, step by step.

I built it as a learning project. It is work in progress and it is not used in production.

## What the data is

All documents belong to a made-up investment fund, "Varnholt Capital". The people, the deals and the documents are invented by a seeded generator (`src/lab/datagen/`). Same seed, same data. There is no real client, employer or person data in this repo.

## How it is made

- An AI coding agent writes the code.
- I design the system, set the requirements, make each decision and check the result.
- Each step ends with a short decision record in `decisions/`: two options, the choice, why, and what is lost. There are 12 records now.
- The rule of the project: first build a part by hand in its simplest form, then compare it with a ready tool. Measure first, then tune.

## What is built

- **Corpus generator.** About 256 documents in docx, pptx, xlsx, pdf, eml (email) and vtt (call transcripts). Each has access rights (groups and users). A larger generated corpus sits next to it, with its own 150-question golden set (`lab.datagen.large`).
- **Ingestion** (`src/lab/rag/crack.py`, `chunk.py`, `ingest.py`). Text extraction from all six formats. Tables from Word and PDF stay as Markdown rows. Two chunkers: fixed-size windows with overlap, and a structure-aware chunker that follows sections. An optional context prefix before each chunk (`contextualize.py`). Incremental ingestion with a fingerprint manifest, so only changed files are processed again. Retry with backoff on rate limits.
- **Search.** BM25 written by hand (`bm25.py`). Vector search with cosine (`vector.py`) on a real local embedding model, `BAAI/bge-small-en-v1.5`, through fastembed. Hybrid search fused with Reciprocal Rank Fusion, k = 60 (`rrf.py`, `search.py`).
- **HNSW measurement** (`hnsw_demo.py`). faiss HNSW against exact (flat) search on 50,000 synthetic vectors blended from the real chunk vectors. It reports time per question and recall@10 at different efSearch and M.
- **Access rights** (`access.py`). The permission filter runs inside the search (pre-filter). It is compared with filtering after the search and with no filter. Tests prove that a new analyst never gets the salary document (`tests/test_access.py`). A forbidden question gets the same answer as a question with no answer.
- **Answer step** (`answer.py`). The checks are in code around the model. Every cited chunk must be one the user may see and one that was retrieved. If not, the answer is replaced with "I don't have an answer".
- **One exit gate** (`gate.py`). The answer step, the agent loop and the LangGraph loop all pass the same check before the text reaches the user: every citation must be in the evidence that this request really found. The same "nothing relevant" threshold sits in the search, so every path refuses the same questions. One trace line per request on every path.
- **Agent loop** (`agent.py`), written by hand. At most 5 steps. The model only picks a tool. Narrow tools run fixed SQL over the deal ledger (sqlite in memory) for counting questions. The tools are bound to one user before the loop starts.
- **MCP server** (`mcp_server.py`) with one tool, `search_documents`. It calls the same answer function as the command line. The user comes from the `LAB_USER` environment variable over stdio, and the server fails closed without it. There is also a small MCP client (`mcp_client.py`).
- **LangChain and LangGraph** versions (`lc.py`, `lc_graph.py`) next to the hand-built ones, for comparison.
- **Cost estimate** command (`cost.py`).
- **Evaluation of the search** (`evaluate.py`, `eval/golden.yaml`). A golden set of 38 questions: 30 core (15 normal, 5 with no answer, 5 forbidden for the asker's role, 5 counting) plus 8 on long documents. It reports hit rate@k and MRR for keyword, vector and hybrid search.
- **Evaluation of the answers** (`evaluate_answers.py`). Every golden question goes through the answer step or the agent loop as its asker, and the measure checks what the user saw: the right fact, "I don't have an answer" where it belongs, no leak of a hidden fact (also: did the fact reach the model?), citations into the expected documents, a ledger tool on counting questions, time and tokens. Every answer is saved to a file, so a person can read what the checks cannot judge. The golden set, both measures and their files live in one module (`golden.py`).
- **Tests.** 203 tests pass, 4 skip (`uv run pytest`).

## Limits

- There is no real LLM in the lab yet. The answer and agent steps run against test fakes behind a model interface. Only the embeddings use a real local model. So the answer measure on the fakes measures the search and the gates, not a model: a fake cannot read, and without the keyword gate it never refuses.
- The answer measure compares words. A right fact in other words counts as wrong.
- Identity is simplified. `LAB_USER` is a name, not a credential. Anyone who can set it can act as that user.
- No cloud deployment.
- Work in progress.

## How to run

Python 3.12+ and uv.

```bash
uv sync
uv run python -m lab.datagen
uv run pytest
uv run python -m lab.rag.evaluate
uv run python -m lab.rag.evaluate_answers --save .cache/measures/answers-fake.json
uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim
uv run python -m lab.rag.agent "How much did we invest in total in 2024?" --user ruth
uv run python -m lab.rag.hnsw_demo
uv run python -m lab.rag.mcp_server
```

The first search or evaluation embeds all chunks. It takes about 25-30 seconds. The vectors are cached in `.cache/`.

## License

MIT. See `LICENSE`.
