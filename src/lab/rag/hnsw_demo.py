"""HNSW next to exhaustive search: time per question and recall@10.

Exhaustive search compares the question with every vector: exact, but the work grows with the number of
vectors. HNSW builds a graph of near neighbours once, then walks the graph: much less work, but it can miss
a true neighbour. `efSearch` is how wide the walk is: wider = slower and closer to exact.

    recall@10 = how many of the exact top 10 HNSW also found, divided by 10, averaged over the questions

Both indexes come from faiss (faiss-cpu): IndexFlatIP is the exhaustive one, IndexHNSWFlat the graph.
Inner product on vectors of length 1 is cosine, the same score as vector.py. The HNSW index uses L2
distance: on vectors of length 1 it gives the same order as cosine.

The data: our real chunk vectors (about 300) are too few for HNSW to matter. ALL 50 000 INDEXED VECTORS ARE
SYNTHETIC, made from the real ones. Each is a blend of three random real chunk vectors (random weights) plus a
little noise, scaled back to length 1: like a document that mixes the topics of three real ones. The questions
are 200 new blends made the same way, not copies of indexed vectors. Fixed seeds: the same numbers every run.
The real vectors themselves are left out: many of our template documents are near copies of each other, and
near copies make "the exact top 10" a matter of tiny score differences (measured: recall@10 at efSearch 64
fell from 0.99 to 0.87 with them in).
SIMPLIFICATION: real documents are not blends; recall on a real corpus can be different.

    uv run python -m lab.rag.hnsw_demo
    uv run python -m lab.rag.hnsw_demo --m 4
    uv run python -m lab.rag.hnsw_demo --large   # first the REAL chunk vectors of the large corpus and its 150
                                                 # golden questions, then 50 000 blends of them (decision 0011)
"""

from __future__ import annotations

import argparse
import time

import faiss
import numpy as np

TOTAL = 50_000
QUESTIONS = 200
NOISE = 0.02  # noise per number, added after the blend
M = 16  # links per vector in the graph (faiss: "higher is more accurate but uses more RAM")
EF_CONSTRUCTION = 128  # how wide the walk is while building
EF_SEARCH = (16, 64, 256)
K = 10


def unit(rows: np.ndarray) -> np.ndarray:
    return (rows / np.linalg.norm(rows, axis=1, keepdims=True)).astype("float32")


def blends(real: np.ndarray, n: int, noise: float, seed: int) -> np.ndarray:
    """n synthetic vectors: each one = w1*a + w2*b + w3*c + noise, for three random real vectors a, b, c."""
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(real), size=(n, 3))
    weights = rng.dirichlet([1.0, 1.0, 1.0], size=n)  # three random weights that add up to 1
    mixed = (real[picks] * weights[:, :, None]).sum(axis=1)
    return unit(mixed + rng.normal(0, noise, size=mixed.shape))


def per_question_ms(index: faiss.Index, questions: np.ndarray, k: int) -> tuple[float, np.ndarray]:
    """Ask one question at a time, like a user does. Returns (ms per question, ids of the top k)."""
    found, started = [], time.perf_counter()
    for q in questions:
        found.append(index.search(q[None, :], k)[1][0])
    return 1000 * (time.perf_counter() - started) / len(questions), np.array(found)


def recall(exact: np.ndarray, approximate: np.ndarray) -> float:
    return float(np.mean([len(set(e) & set(a)) / len(e) for e, a in zip(exact, approximate)]))


def main() -> None:
    from .ingest import open_index

    ap = argparse.ArgumentParser()
    ap.add_argument("--total", type=int, default=TOTAL)
    ap.add_argument("--m", type=int, default=M)
    ap.add_argument("--ef", type=int, nargs="+", default=list(EF_SEARCH))
    ap.add_argument("--noise", type=float, default=NOISE)
    ap.add_argument("--large", action="store_true", help="the large corpus: real vectors first, then blends")
    args = ap.parse_args()

    if args.large:
        real, real_questions = large_vectors()
        print(f"REAL: {len(real)} real chunk vectors of the large corpus, {real.shape[1]} numbers each; "
              f"{len(real_questions)} real golden questions; top {K}")
        compare_indexes(real, real_questions, args)
        print("\nSYNTHETIC, as in the main demo but blended from the large corpus:")
    else:
        real = unit(open_index().vectors.vectors)
    vectors = blends(real, args.total, args.noise, seed=1)
    questions = blends(real, QUESTIONS, args.noise, seed=2)
    print(f"{len(vectors)} vectors (all synthetic, blended from {len(real)} real), {vectors.shape[1]} numbers each; "
          f"{len(questions)} synthetic questions; top {K}")
    compare_indexes(vectors, questions, args)


def large_vectors() -> tuple[np.ndarray, np.ndarray]:
    """The large corpus (decision 0011): its real chunks (fixed, 510 / 128) and its golden questions, as
    vectors of length 1. The vectors come from the same cache as `evaluate --large`."""
    import yaml

    from .cache import CACHE_DIR_LARGE, BatchedEmbedder, CachedEmbedder
    from .chunk import chunk_all
    from .crack import load_documents
    from .embed import MODEL_NAME, LocalModel
    from .pipeline import DATA_LARGE, GOLDEN_LARGE

    model = LocalModel()
    embedder = BatchedEmbedder(CachedEmbedder(model, MODEL_NAME, CACHE_DIR_LARGE))
    chunks = chunk_all(load_documents(DATA_LARGE), model)
    golden = yaml.safe_load(GOLDEN_LARGE.read_text(encoding="utf-8"))
    questions = np.array([embedder.embed_query(q["question"]) for q in golden])
    return unit(embedder.embed_documents([c.text for c in chunks])), unit(questions)


def compare_indexes(vectors: np.ndarray, questions: np.ndarray, args) -> None:
    flat = faiss.IndexFlatIP(vectors.shape[1])
    flat.add(vectors)
    exact_ms, exact = per_question_ms(flat, questions, K)
    print(f"\nexhaustive (IndexFlatIP): {exact_ms:.3f} ms per question, recall@{K} 1.000 (the reference)")

    hnsw = faiss.IndexHNSWFlat(vectors.shape[1], args.m)
    hnsw.hnsw.efConstruction = EF_CONSTRUCTION
    started = time.perf_counter()
    hnsw.add(vectors)
    print(f"HNSW build (M={args.m}, efConstruction={EF_CONSTRUCTION}): {time.perf_counter() - started:.1f} s")
    for ef in args.ef:
        hnsw.hnsw.efSearch = ef
        ms, approximate = per_question_ms(hnsw, questions, K)
        print(f"HNSW efSearch={ef:<4}: {ms:.3f} ms per question, recall@{K} {recall(exact, approximate):.3f}")


if __name__ == "__main__":
    main()
