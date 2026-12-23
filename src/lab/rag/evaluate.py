"""Run golden questions through the three searches and print where the expected answer lands.

    uv run python -m lab.rag.evaluate                                # top 5, as served: fixed chunks, title in front
    uv run python -m lab.rag.evaluate --k 3
    uv run python -m lab.rag.evaluate --chunker structure --context none --neighbours 1
    uv run python -m lab.rag.evaluate --compare                      # one line per configuration
    uv run python -m lab.rag.evaluate --large                        # the large corpus (decision 0011)

The questions, the places and the numbers (hit rate@k, MRR) are in golden.py: `measure(...)` gives one
Measure, and every line here reads it. Answers, not only search: evaluate_answers.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .cache import CACHE_DIR_LARGE, BatchedEmbedder, CachedEmbedder
from .chunk import CHUNK_SIZE, CHUNKERS, OVERLAP, chunk_all
from .crack import load_documents
from .embed import MODEL_NAME, Embedder, LocalModel, Tokenizer
from .golden import GOLDEN, GOLDEN_LARGE, MODES, Measure, load_golden, measure
from .ingest import CONTEXT
from .pipeline import CONTEXTS, DATA, DATA_LARGE, build
from .search import SearchIndex


def build_index(data_dir: Path, tokenizer: Tokenizer, embedder: Embedder,
                size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> SearchIndex:
    return SearchIndex(chunk_all(load_documents(data_dir), tokenizer, "fixed", size, overlap), embedder)


def print_table(result: Measure, golden: list[dict], type: str, extra: str = "") -> None:
    by_id = {question["id"]: question for question in golden}
    print(f"{'id':4} {'keyword':>7} {'vector':>7} {'hybrid':>7}  question")
    for qid in result.ids(type):
        places = " ".join(f"{result.places[qid][mode] or '-':>7}" for mode in MODES)
        where = f"  [{by_id[qid][extra]}]" if extra and by_id[qid].get(extra) else ""
        print(f"{qid:4} {places}  {by_id[qid]['question']}{where}")
    n, k = len(result.ids(type)), result.k
    found = " ".join(f"{str(result.hits(m, type)) + '/' + str(n):>7}" for m in MODES)
    print(f"\n{'hit':4} {found}      in the top {k}")
    print(f"{'rate':4} {' '.join(f'{result.hit_rate(m, type):>7.2f}' for m in MODES)}      hit rate@{k}")
    print(f"{'MRR':4} {' '.join(f'{result.mrr(m, type):>7.2f}' for m in MODES)}      mean of 1/place\n")


def summary(result: Measure, type: str) -> str:
    """'15/14/15  0.93/0.84/0.97': hits and MRR for keyword/vector/hybrid."""
    hits = "/".join(f"{result.hits(m, type):>2}" for m in MODES)
    ranks = "/".join(f"{result.mrr(m, type):.2f}" for m in MODES)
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
                result = measure(pipe.index, golden, args.k, args.neighbours, pipe.chunks)
                print(f"{chunker:9} {size:>4} {overlap:>3} {context:8} {len(pipe.chunks):>6} | "
                      f"{summary(result, 'normal'):<26} | {summary(result, 'long'):<26}", flush=True)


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
    ap.add_argument("--context", choices=CONTEXTS, default=CONTEXT, help="default: as in the served index")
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
    golden = load_golden(args.golden)
    if args.compare:
        compare(docs, model, embedder, golden, args)
        return report_time(embedder)

    pipe = build(docs, model, embedder, args.chunker, args.chunk_size, args.overlap, args.context, fast=args.large)
    print(f"{len(pipe.chunks)} chunks ({args.chunker}, size {args.chunk_size}, overlap {args.overlap}, "
          f"context {args.context}).\n")
    print(f"NORMAL questions: place of the expected DOCUMENT in the top {args.k} ('-' = not there).\n")
    result = measure(pipe.index, golden, args.k, args.neighbours, pipe.chunks)
    print_table(result, golden, "normal")
    print(f"LONG questions: place of the CHUNK that holds the answer in the top {args.k}"
          f"{f', with {args.neighbours} neighbour(s) on each side' if args.neighbours else ''}.\n")
    print_table(result, golden, "long", extra="section")
    report_time(embedder)


def report_time(embedder) -> None:
    if isinstance(embedder, BatchedEmbedder) and embedder.seconds:
        print(f"embedding of new texts: {embedder.seconds:,.0f} s (cached for the next run)", file=sys.stderr)


if __name__ == "__main__":
    main()
