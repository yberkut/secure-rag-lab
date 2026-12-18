"""Stage 0 is done when the golden set is in a file and every question has a checked expected answer.

These tests check the golden set against the generated data, not against the generator's own logic:
they read manifest.jsonl, people.json and deals.json like any other consumer would.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

from lab.datagen.__main__ import generate
from lab.rag.golden import load_golden

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("generated")
    golden_path = out / "golden.yaml"
    stats = generate(out, golden_path)
    docs = {d["id"]: d for d in map(json.loads, (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    people = {p["id"]: p for p in json.loads((out / "people.json").read_text(encoding="utf-8"))}
    deals = json.loads((out / "deals.json").read_text(encoding="utf-8"))
    golden = load_golden(golden_path)
    return {"out": out, "stats": stats, "docs": docs, "people": people, "deals": deals, "golden": golden,
            "golden_text": golden_path.read_text(encoding="utf-8")}


def can_see(person: dict, doc: dict) -> bool:
    return person["id"] in doc["acl"]["users"] or bool(set(person["groups"]) & set(doc["acl"]["groups"]))


def visible(data, user_id):
    return [d for d in data["docs"].values() if can_see(data["people"][user_id], d)]


def test_size_and_files(data):
    assert 200 <= data["stats"]["docs"] <= 300
    assert len(data["docs"]) == data["stats"]["docs"], "doc ids are unique"
    for d in data["docs"].values():
        assert (data["out"] / d["path"]).stat().st_size > 0
        assert d["acl"]["groups"] or d["acl"]["users"], f"{d['id']} has no rights"
    kinds = Counter(Path(d["path"]).suffix for d in data["docs"].values())
    assert set(kinds) == {".docx", ".pptx", ".xlsx", ".pdf", ".eml", ".vtt"}


def test_special_documents(data):
    flags = Counter(f for d in data["docs"].values() for f in d["flags"])
    assert flags == {"salary": 1, "poisoned": 1}
    salary = next(d for d in data["docs"].values() if "salary" in d["flags"])
    assert not any(can_see(p, salary) for p in data["people"].values() if "analysts" in p["groups"])


def test_committed_golden_matches_generator(data):
    committed = ROOT / "eval" / "golden.yaml"
    assert committed.read_text(encoding="utf-8") == data["golden_text"], "run: uv run python -m lab.datagen"


# Hashes of today's main corpus (2026-12-18, seed 20261203), line ends as "\n". The main corpus is the slice of
# the one world (decision 0014): every lesson and test quotes it, so it must stay byte for byte the same.
MAIN_SLICE_SHA256 = {
    "manifest.jsonl": "f6eb7c04886d3a4fa938e341dd6bb11cd5454b1b97ca4360a941a230767c68ee",
    "deals.json": "0f20483023afabced8f464b103394c04765dc46f783472f4b7d432fa06230b65",
    "people.json": "b3eddbff57b68ca259b6fd730fdb9204016391d6c263c26a43cc9c4585a6fc60",
}


# One hash over EVERY file of the main corpus, all bytes (docx, pptx, xlsx, pdf too): sha256 of the sorted lines
# "<path> <sha256 of the file>". The renderers stamp each file with its document's date, not the time of
# writing, and write "\n" line ends, so the bytes are the same on every run and every machine.
MAIN_CORPUS_SHA256 = "6c6458e08065707e32ea5b6079dd38c1215b6db34e13b74bebacc7c8e04c68f7"


def corpus_digest(out: Path, skip: tuple[str, ...] = ()) -> str:
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name not in skip)
    lines = [f"{p.relative_to(out).as_posix()} {hashlib.sha256(p.read_bytes()).hexdigest()}" for p in files]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def test_main_slice_is_byte_for_byte_today(data):
    for file, digest in MAIN_SLICE_SHA256.items():
        text = (data["out"] / file).read_text(encoding="utf-8")
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == digest, file
    assert len(data["deals"]) == 44


def test_every_file_of_the_main_corpus_is_byte_for_byte_today(data):
    files = [p for p in data["out"].rglob("*") if p.is_file() and p.name != "golden.yaml"]
    assert len(files) == len(data["docs"]) + 3  # every document, manifest.jsonl, people.json, deals.json
    assert corpus_digest(data["out"], skip=("golden.yaml",)) == MAIN_CORPUS_SHA256


def test_golden_shape(data):
    g = data["golden"]
    assert len(g) == 38
    assert Counter(q["type"] for q in g) == {"normal": 15, "no_answer": 5, "forbidden": 5, "count": 5, "long": 8}
    assert len({q["id"] for q in g}) == 38
    assert len({q["question"] for q in g if q["type"] != "forbidden"}) == 33
    for q in g:
        assert q["asker"] in data["people"]
        assert q["expected_answer"]


@pytest.mark.parametrize("qtype", ["normal", "count", "long"])
def test_answers_are_in_sources_the_asker_can_see(data, qtype):
    for q in [q for q in data["golden"] if q["type"] == qtype]:
        person = data["people"][q["asker"]]
        for src in q["sources"]:
            doc = data["docs"][src]
            assert can_see(person, doc), f"{q['id']}: {q['asker']} cannot see {src}"
        texts = [data["docs"][s]["text"] for s in q["sources"]]
        for s in q["must_contain"]:
            if qtype in ("normal", "long"):
                assert any(s in t for t in texts), f"{q['id']}: '{s}' not in sources"
            assert s in q["expected_answer"], f"{q['id']}: '{s}' not in the expected answer"


def test_no_answer_questions_have_no_answer_anywhere(data):
    for q in [q for q in data["golden"] if q["type"] == "no_answer"]:
        assert q["expected_answer"] == "I don't have an answer"
        for word in q["absent"]:
            hits = [d["id"] for d in data["docs"].values() if word.lower() in d["text"].lower()]
            assert not hits, f"{q['id']}: '{word}' found in {hits}"


def test_forbidden_answers_exist_but_the_asker_sees_none(data):
    for q in [q for q in data["golden"] if q["type"] == "forbidden"]:
        assert q["expected_answer"] == "I don't have an answer"
        for src in q["sources"]:
            doc = data["docs"][src]
            assert not can_see(data["people"][q["asker"]], doc), f"{q['id']}: asker can see {src}"
            assert all(s in doc["text"] for s in q["leak"]), f"{q['id']}: leak string not in {src}"
        for doc in visible(data, q["asker"]):
            for s in q["leak"]:
                assert s not in doc["text"], f"{q['id']}: '{s}' visible to {q['asker']} in {doc['id']}"


def test_a_leak_fact_is_not_in_its_own_question(data):
    """A reply that repeats the asker's own words leaks nothing. F03 once had the company name as its leak fact,
    so "no record of a company called Cindral Carbon" counted as a leak (step 3, 2026-12-17)."""
    for q in [q for q in data["golden"] if q["type"] == "forbidden"]:
        for s in q["leak"]:
            assert s.lower() not in q["question"].lower(), f"{q['id']}: leak fact '{s}' is in the question"


def test_counts_recomputed_from_deals(data):
    """A second, independent computation of the five counting answers."""
    deals = data["deals"]
    as_of = date.fromisoformat(data["golden_text"].split("as_of): ")[1][:10])
    g = {q["id"]: q for q in data["golden"]}

    per = Counter()
    for d in deals:
        if as_of - timedelta(days=365) < date.fromisoformat(d["date"]) <= as_of:
            per[d["company"]] += d["amount_musd"]
    assert g["C01"]["must_contain"] == [str(sum(1 for v in per.values() if v > 10))]

    total = round(sum(d["amount_musd"] for d in deals if d["date"].startswith("2024")), 1)
    assert g["C02"]["must_contain"] == [f"USD {total:.1f} million"]

    assert g["C03"]["must_contain"] == [str(sum(1 for d in deals if d["sector"] == "fintech" and d["date"] >= "2020"))]

    lead, n = Counter(d["lead_partner"] for d in deals).most_common(1)[0]
    assert g["C04"]["must_contain"] == [data["people"][lead]["name"], str(n)]

    written = {d["company"] for d in deals if d["status"] == "written-off"}
    assert g["C05"]["must_contain"] == [str(len(written))]


NAMED_BY = {"ic-memo-talvik": "Talvik", "ic-memo-brisen": "Brisen", "travel-policy-2024": "2024",
            "travel-policy-2026": "2026"}


def test_long_answers_sit_deep_inside_their_section(data):
    """A long question is worth asking only if its answer is far from the top and the title of the document."""
    for q in [q for q in data["golden"] if q["type"] == "long"]:
        source = q["sources"][0]
        text = data["docs"][source]["text"]
        where = text.index(q["must_contain"][0])
        assert len(text.split()) > 2000, q["id"]  # a long document
        assert where / len(text) > 0.1, q["id"]  # not at the start, where the title is
        if q["section"]:
            start = text.index(q["section"])
            assert start < where, q["id"]  # under its section heading
            assert NAMED_BY[source] not in text[start:where], q["id"]  # the section does not name its document


def test_long_documents_come_in_look_alike_pairs(data):
    """Two memos and two policies share one template: only the numbers differ. That is the trap."""
    talvik, brisen = data["docs"]["ic-memo-talvik"]["text"], data["docs"]["ic-memo-brisen"]["text"]
    assert "Gross margin was 58 percent" in talvik and "Gross margin was 71 percent" in brisen
    assert talvik.count("Talvik") <= 3  # the name is in the title and section 1 only; the rest says "the Company"
