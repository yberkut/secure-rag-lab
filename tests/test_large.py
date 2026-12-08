"""The LARGE corpus next to the main one (decision 0011): size, rights, long documents, golden set.

Like test_golden.py, the checks read what the generator wrote (manifest.jsonl, people.json, the golden file),
not its inner logic. The main corpus and its golden set are not touched here; their own tests still stand.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import yaml

from lab.datagen.large import generate
from lab.rag.cache import BatchedEmbedder, CachedEmbedder
from lab.rag.chunk import Chunk
from lab.rag.embed import FakeEmbedder
from lab.rag.vector import VectorIndex

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    out = tmp_path_factory.mktemp("generated-large")
    golden_path = out / "golden-large.yaml"
    stats = generate(out, golden_path)
    docs = {d["id"]: d for d in map(json.loads, (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    people = {p["id"]: p for p in json.loads((out / "people.json").read_text(encoding="utf-8"))}
    return {"out": out, "stats": stats, "docs": docs, "people": people,
            "golden": yaml.safe_load(golden_path.read_text(encoding="utf-8")),
            "golden_text": golden_path.read_text(encoding="utf-8")}


def can_see(person: dict, doc: dict) -> bool:
    return person["id"] in doc["acl"]["users"] or bool(set(person["groups"]) & set(doc["acl"]["groups"]))


def words(text: str) -> int:
    return len(text.split())


def test_committed_golden_matches_generator(large):
    committed = ROOT / "eval" / "golden-large.yaml"
    assert committed.read_text(encoding="utf-8") == large["golden_text"], "run: uv run python -m lab.datagen.large"


def test_size_files_and_rights(large):
    docs = large["docs"]
    assert 1800 <= len(docs) <= 2300
    assert large["stats"]["long"] == 150
    assert len({d["path"] for d in docs.values()}) == len(docs)
    for d in docs.values():
        assert (large["out"] / d["path"]).stat().st_size > 0
        assert d["acl"]["groups"] or d["acl"]["users"], f"{d['id']} has no rights"
        assert set(d["acl"]["users"]) <= set(large["people"])
    assert {Path(d["path"]).suffix for d in docs.values()} == {".docx", ".pptx", ".pdf", ".eml", ".vtt"}
    # the same kinds of rights as the main corpus: deal papers are not for finance, mail only for its owner
    for d in docs.values():
        if d["kind"] in ("investment-memo", "board-deck", "committee-memo", "portfolio-review", "diligence-report"):
            assert set(d["acl"]["groups"]) <= {"partners", "analysts"} and "partners" in d["acl"]["groups"]
        if d["source"] == "mail":
            assert len(d["acl"]["users"]) == 1 and not d["acl"]["groups"]


def test_short_and_long_documents(large):
    lengths = {i: words(d["text"]) for i, d in large["docs"].items()}
    long = [i for i, n in lengths.items() if n > 800]
    assert len(long) == 150
    # about 2,000 to 6,000 tokens: the model makes about 1.15 tokens of a word in these texts (measured)
    assert all(1300 <= lengths[i] <= 5400 for i in long), sorted(lengths[i] for i in long)[:3]
    assert statistics.median(lengths.values()) < 120  # most documents stay short, as in the main corpus


def test_long_documents_are_not_one_template(large):
    """Six families, look-alikes inside a family, and sentences that rarely repeat."""
    long = [d for d in large["docs"].values() if words(d["text"]) > 800]
    assert Counter(d["kind"] for d in long) == {"committee-memo": 40, "portfolio-review": 30, "policy": 24,
                                                 "committee-meeting": 20, "diligence-report": 20, "side-letter": 16}
    sentences = [s for d in long for s in re.split(r"(?<=\.) ", d["text"]) if len(s) > 30]
    assert len(set(sentences)) / len(sentences) > 0.5
    reviews = Counter(d["title"].split(",")[0] for d in long if d["kind"] == "portfolio-review")
    assert set(reviews.values()) == {3}, "each reviewed company has three look-alike quarters"


def test_golden_shape(large):
    g = large["golden"]
    assert Counter(q["type"] for q in g) == {"normal": 50, "long": 100}
    assert len({q["id"] for q in g}) == 150
    assert len({q["question"] for q in g}) == 150
    long = [q for q in g if q["type"] == "long"]
    assert Counter(q["family"] for q in long) == {"memo": 27, "review": 20, "policy": 18, "meeting": 12,
                                                  "diligence": 13, "side-letter": 10}
    where = Counter(q["where"] for q in long)
    assert min(where["start"], where["middle"], where["end"]) >= 15, where


def test_answers_are_in_sources_the_asker_can_see(large):
    docs, people = large["docs"], large["people"]
    for q in large["golden"]:
        main = docs[q["sources"][0]]
        assert can_see(people[q["asker"]], main), q["id"]
        for must in q["must_contain"]:
            assert must in main["text"], q["id"]
            if q["type"] == "long":  # one place only, so "the chunk with the answer" is not ambiguous
                assert main["text"].count(must) == 1, q["id"]
            assert must not in q["question"], q["id"]


def chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(chunk_id=chunk_id, doc_id=chunk_id, title="", group_ids=(), user_ids=(), text=text)


def test_fast_vector_search_gives_the_same_order():
    texts = ["dividend cut", "office move", "dividend cut announced", "board meeting", "cut the dividend now"]
    chunks = [chunk(str(n), t) for n, t in enumerate(texts)]
    slow = VectorIndex(chunks, FakeEmbedder())
    fast = VectorIndex(chunks, FakeEmbedder(), fast=True)
    for query in ("dividend cut", "board", "office"):
        a, b = slow.search(query, k=5), fast.search(query, k=5)
        assert [i for i, _ in a] == [i for i, _ in b]
        assert [s for _, s in a] == pytest.approx([s for _, s in b])
    assert [i for i, _ in fast.search("dividend", k=5, allowed=lambda chunk_id: chunk_id == "1")] == ["1"]


def test_batched_embedder_keeps_the_order_and_the_cache(tmp_path):
    cached = CachedEmbedder(FakeEmbedder(), "fake", tmp_path)
    batched = BatchedEmbedder(cached, batch=2)
    texts = ["a much longer text here", "b", "c d", "a much longer text here"]
    rows = batched.embed_documents(texts)
    assert np.array_equal(rows, FakeEmbedder().embed_documents(texts))
    assert cached.misses == 3  # the repeated text is embedded once
    assert CachedEmbedder(FakeEmbedder(), "fake", tmp_path).vectors.keys() == cached.vectors.keys()
    assert np.array_equal(batched.embed_query("b"), FakeEmbedder().embed_query("b"))
