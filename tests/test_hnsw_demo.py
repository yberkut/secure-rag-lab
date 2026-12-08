"""HNSW next to exhaustive search, lesson 04: the measuring parts of hnsw_demo.py."""

from __future__ import annotations

import faiss
import numpy as np

from lab.rag.hnsw_demo import blends, per_question_ms, recall, unit


def test_recall_counts_the_shared_ids():
    assert recall(np.array([[1, 2, 3, 4]]), np.array([[4, 3, 9, 8]])) == 0.5


def test_blends_have_length_1_and_the_same_seed_gives_the_same_vectors():
    real = unit(np.random.default_rng(1).normal(size=(5, 8)))
    one, two = blends(real, 50, noise=0.02, seed=3), blends(real, 50, noise=0.02, seed=3)
    assert one.shape == (50, 8) and np.array_equal(one, two)
    assert np.allclose(np.linalg.norm(one, axis=1), 1, atol=1e-5)
    assert not np.array_equal(one, blends(real, 50, noise=0.02, seed=4))  # questions use another seed


def test_a_wide_hnsw_walk_on_small_data_finds_the_exact_top_k():
    vectors = unit(np.random.default_rng(2).normal(size=(500, 16)))
    questions = unit(np.random.default_rng(3).normal(size=(20, 16)))
    flat = faiss.IndexFlatIP(16)
    flat.add(vectors)
    hnsw = faiss.IndexHNSWFlat(16, 16)
    hnsw.add(vectors)
    hnsw.hnsw.efSearch = 500  # walk the whole graph
    _, exact = per_question_ms(flat, questions, 10)
    _, approximate = per_question_ms(hnsw, questions, 10)
    assert recall(exact, approximate) == 1.0
