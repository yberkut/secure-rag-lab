"""Run golden questions through the three searches and print where the expected answer lands.

    uv run python -m lab.rag.evaluate                                # top 5, fixed chunks, no context
    uv run python -m lab.rag.evaluate --k 3
    uv run python -m lab.rag.evaluate --chunker structure --context prefix --neighbours 1
    uv run python -m lab.rag.evaluate --compare                      # one line per configuration
    uv run python -m lab.rag.evaluate --large                        # the large corpus (decision 0011)

Two kinds of questions:
    normal (15)  short documents. Right = a chunk of the expected DOCUMENT is in the top k.
    long (8)     the answer sits in the middle of a long document. Right = the CHUNK that holds the answer
                 text (from the expected document) is in the top k. With --neighbours, the chunk plus its
                 neighbours counts (expand.py).

Two numbers per search mode:
    hit rate@k   share of questions with a right result in the top k. With one expected document per
                 question this is the same as recall@k.
    MRR          mean of 1 / place of the first right result (0 if it is not in the top k).
                 Place 1 gives 1, place 2 gives 0.5, place 5 gives 0.2. It rewards "high in the list".

Counting questions need a table tool (stage 5). NOT YET: there is no permission filter here.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .cache import CACHE_DIR_LARGE, BatchedEmbedder, CachedEmbedder
from .chunk import CHUNK_SIZE, CHUNKERS, OVERLAP, chunk_all
from .crack import load_documents
from .embed import MODEL_NAME, Embedder, LocalModel, Tokenizer
from .expand import expand
from .pipeline import CONTEXTS, DATA, DATA_LARGE, GOLDEN, GOLDEN_LARGE, Pipeline, build
from .search import SearchIndex

MODES = ("keyword", "vector", "hybrid")


def build_index(data_dir: Path, tokenizer: Tokenizer, embedder: Embedder,
                size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> SearchIndex:
    return SearchIndex(chunk_all(load_documents(data_dir), tokenizer, "fixed", size, overlap), embedder)


def place_of_expected(index: SearchIndex, mode: str, question: dict, k: int) -> int | None:
    """Place (1 = first) of the first chunk from an expected document, or None if it is not in the top k."""
    hits = getattr(index, mode)(question["question"], k)
    for place, (chunk_id, _) in enumerate(hits, start=1):
        if index.chunks[chunk_id].doc_id in question["sources"]:
            return place
    return None


def place_of_answer(pipe: Pipeline, mode: str, question: dict, k: int, neighbours: int = 0) -> int | None:
    """Place of the first result from an expected document whose ORIGINAL text holds the answer."""
    hits = getattr(pipe.index, mode)(question["question"], k)
    if neighbours:
        results = [(e.chunk_id, e.text) for e in expand(hits, list(pipe.chunks.values()), neighbours)]
    else:
        results = [(chunk_id, pipe.chunks[chunk_id].text) for chunk_id, _ in hits]
    answer = question["must_contain"][0]
    for place, (chunk_id, text) in enumerate(results, start=1):
        # " ".join(split()): a PDF wraps long lines, so a new line can stand where the answer has a space
        if pipe.chunks[chunk_id].doc_id in question["sources"] and answer in " ".join(text.split()):
            return place
    return None


def evaluate(index: SearchIndex, golden: list[dict], k: int) -> list[dict]:
    rows = []
    for question in golden:
        if question["type"] == "normal":
            rows.append({"id": question["id"], "question": question["question"],
                         **{mode: place_of_expected(index, mode, question, k) for mode in MODES}})
    return rows


def evaluate_long(pipe: Pipeline, golden: list[dict], k: int, neighbours: int = 0) -> list[dict]:
    rows = []
    for question in golden:
        if question["type"] == "long":
            rows.append({"id": question["id"], "question": question["question"], "section": question["section"],
                         **{mode: place_of_answer(pipe, mode, question, k, neighbours) for mode in MODES}})
    return rows


def hit_rate(places: list[int | None]) -> float:
    return sum(p is not None for p in places) / len(places)


def mrr(places: list[int | None]) -> float:
    return sum(1 / p for p in places if p is not None) / len(places)


def print_table(rows: list[dict], k: int, extra: str = "") -> None:
    print(f"{'id':4} {'keyword':>7} {'vector':>7} {'hybrid':>7}  question")
    for row in rows:
        places = " ".join(f"{row[mode] or '-':>7}" for mode in MODES)
        where = f"  [{row[extra]}]" if extra and row[extra] else ""
        print(f"{row['id']:4} {places}  {row['question']}{where}")
    found = " ".join(f"{f'{sum(row[m] is not None for row in rows)}/{len(rows)}':>7}" for m in MODES)
    print(f"\n{'hit':4} {found}      in the top {k}")
    print(f"{'rate':4} {' '.join(f'{hit_rate([r[m] for r in rows]):>7.2f}' for m in MODES)}      hit rate@{k}")
    print(f"{'MRR':4} {' '.join(f'{mrr([r[m] for r in rows]):>7.2f}' for m in MODES)}      mean of 1/place\n")


def summary(rows: list[dict]) -> str:
    """'15/14/15  0.93/0.84/0.97': hits and MRR for keyword/vector/hybrid."""
    hits = "/".join(f"{sum(r[m] is not None for r in rows):>2}" for m in MODES)
    ranks = "/".join(f"{mrr([r[m] for r in rows]):.2f}" for m in MODES)
    return f"{hits}  {ranks}"


def compare(docs, model, embedder, golden, args) -> None:
    print(f"top {args.k}, neighbours {args.neighbours}. Each cell: keyword/vector/hybrid.\n"
          f"hit = questions with a right result in the top {args.k}; MRR = mean of 1/place.\n")
    n_normal = sum(q["type"] == "normal" for q in golden)
    n_long = sum(q["type"] == "long" for q in golden)
    print(f"{'chunker':9} {'size':>4} {'ovl':>3} {'context':8} {'chunks':>6} | "
          f"{f'normal ({n_normal}): hit, MRR':<26} | {f'long ({n_long}): hit, MRR':<26}")
    for chunker in args.chunkers.split(","):
        for pair in args.sizes.split(","):
            size, overlap = map(int, pair.split(":"))
            for context in args.contexts.split(","):
                pipe = build(docs, model, embedder, chunker, size, overlap, context, fast=args.large)
                normal = evaluate(pipe.index, golden, args.k)
                long = evaluate_long(pipe, golden, args.k, args.neighbours)
                print(f"{chunker:9} {size:>4} {overlap:>3} {context:8} {len(pipe.chunks):>6} | "
                      f"{summary(normal):<26} | {summary(long):<26}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--large", action="store_true",
                    help="the large corpus and its golden set (decision 0011); vectors cached in .cache/vectors-large")
    ap.add_argument("--data", type=Path, default=None, help="default: data/generated (--large: data/generated-large)")
    ap.add_argument("--golden", type=Path, default=None, help="default: eval/golden.yaml (--large: eval/golden-large.yaml)")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=OVERLAP)
    ap.add_argument("--chunker", choices=list(CHUNKERS), default="fixed")
    ap.add_argument("--context", choices=CONTEXTS, default="none")
    ap.add_argument("--neighbours", type=int, default=0, help="long questions: count N neighbour chunks too")
    ap.add_argument("--compare", action="store_true", help="one summary line per configuration")
    ap.add_argument("--chunkers", default="fixed,structure", help="--compare: chunkers to try")
    ap.add_argument("--sizes", default="128:32,256:64,510:128", help="--compare: size:overlap pairs")
    ap.add_argument("--contexts", default="none,prefix", help="--compare: contexts to try")
    args = ap.parse_args()

    args.data = args.data or (DATA_LARGE if args.large else DATA)
    args.golden = args.golden or (GOLDEN_LARGE if args.large else GOLDEN)
    model = LocalModel()
    embedder = CachedEmbedder(model, MODEL_NAME)  # vectors are cached in .cache/vectors
    if args.large:
        embedder = BatchedEmbedder(CachedEmbedder(model, MODEL_NAME, CACHE_DIR_LARGE))
    docs = load_documents(args.data)
    golden = yaml.safe_load(args.golden.read_text(encoding="utf-8"))
    if args.compare:
        compare(docs, model, embedder, golden, args)
        return report_time(embedder)

    pipe = build(docs, model, embedder, args.chunker, args.chunk_size, args.overlap, args.context, fast=args.large)
    print(f"{len(pipe.chunks)} chunks ({args.chunker}, size {args.chunk_size}, overlap {args.overlap}, "
          f"context {args.context}).\n")
    print(f"NORMAL questions: place of the expected DOCUMENT in the top {args.k} ('-' = not there).\n")
    print_table(evaluate(pipe.index, golden, args.k), args.k)
    print(f"LONG questions: place of the CHUNK that holds the answer in the top {args.k}"
          f"{f', with {args.neighbours} neighbour(s) on each side' if args.neighbours else ''}.\n")
    print_table(evaluate_long(pipe, golden, args.k, args.neighbours), args.k, extra="section")
    report_time(embedder)


def report_time(embedder) -> None:
    if isinstance(embedder, BatchedEmbedder) and embedder.seconds:
        print(f"embedding of new texts: {embedder.seconds:,.0f} s (cached for the next run)", file=sys.stderr)


if __name__ == "__main__":
    main()
