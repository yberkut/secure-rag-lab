"""Version questions of the LARGE corpus (large_versions.py): an older and a newer version of one paper, both
visible to the asker; the true answer is only in the newer one.

The world checks read the committed golden file and the documents the generator builds (in memory: the
whole large corpus on disk is test_large.py's job). The judge checks run on fake models and a small index made
of the version documents only.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

from lab.datagen.large import assemble, build
from lab.datagen.part import LargeWorld
from lab.datagen.render import write_corpus
from lab.rag.answer import _chunks_in
from lab.rag.embed import FakeEmbedder
from lab.rag.evaluate import build_index
from lab.rag.evaluate_answers import line, report
from lab.rag.gate import NO_ANSWER
from lab.rag.golden import (
    SHOULD_ANSWER,
    Reply,
    holds,
    judge,
    load_golden,
    measure_answers,
    through_answer,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def world():
    core, parts = build()
    docs, golden = assemble(core, parts)
    committed = load_golden(ROOT / "eval" / "golden-large.yaml")
    new = {d.id: d for module, part in parts if module == "large_versions" for d in part.docs}
    return {"docs": {d.id: d for d in docs}, "core": {d.id for d in core.docs}, "new": new,
            "versions": [q for q in committed if q["type"] == "version"],
            "generated": [q for q in golden if q["type"] == "version"]}


# ---------- the generated world ----------

def test_ten_version_questions_each_with_its_older_and_newer_source(world):
    versions = world["versions"]
    assert len(versions) == 10
    assert versions == world["generated"]
    assert [q["id"] for q in versions] == [f"VL{n:03d}" for n in range(1, 11)]
    for q in versions:
        assert q["sources"] == [q["newer"], q["older"]], q["id"]
        assert q["must_contain"] == [q["expected_answer"]], q["id"]
        older, newer = world["docs"][q["older"]], world["docs"][q["newer"]]
        assert older.created < newer.created, q["id"]
        assert older.kind == newer.kind, q["id"]


def test_the_answer_is_in_the_newer_source_only_and_the_older_holds_another_value(world):
    docs = world["docs"]
    for q in world["versions"]:
        older, newer = docs[q["older"]], docs[q["newer"]]
        new_value, old_value = q["expected_answer"], q["stale"][0]
        assert new_value != old_value
        assert holds(newer.text(), new_value) and not holds(older.text(), new_value), q["id"]
        assert holds(older.text(), old_value) and not holds(newer.text(), old_value), q["id"]
        assert not holds(new_value, old_value) and not holds(old_value, new_value), q["id"]
        elsewhere = [d.id for d in docs.values() if d.id != newer.id and new_value in d.text()]
        assert not elsewhere, (q["id"], elsewhere)
        assert new_value not in q["question"] and old_value not in q["question"], q["id"]


def test_the_asker_can_see_both_versions(world):
    for q in world["versions"]:
        for source in (q["older"], q["newer"]):
            assert LargeWorld.can_see(q["asker"], world["docs"][source]), (q["id"], source)


def test_every_new_document_is_a_source_and_follows_the_house_formats(world):
    new = world["new"]
    assert len(new) == 20 and not set(new) & world["core"]
    used = [s for q in world["versions"] for s in q["sources"]]
    assert sorted(used) == sorted(new)
    assert Counter(Path(d.path).suffix for d in new.values()).keys() <= {".pdf", ".docx", ".xlsx", ".eml"}
    for d in new.values():
        assert d.acl_groups or d.acl_users, d.id
        if d.source == "mail":
            assert len(d.acl_users) == 1 and not d.acl_groups and d.path.startswith(f"mail/{d.acl_users[0]}/")


# ---------- the answer measure ----------

def test_a_reply_with_the_older_value_is_wrong(world):
    q = world["versions"][0]
    new, old = q["expected_answer"], q["stale"][0]
    right = judge(q, Reply(f"It is {new} [{q['newer']}#0000]", "x", [f"{q['newer']}#0000"]))
    assert right.right and right.stale is False and right.cited_sources
    stale = judge(q, Reply(f"It is {old} [{q['older']}#0000]", "x", [f"{q['older']}#0000"]))
    assert not stale.right and stale.stale
    both = judge(q, Reply(f"It was {old}, now it is {new} [{q['newer']}#0000]", "x", [f"{q['newer']}#0000"]))
    assert not both.right and both.stale  # the measure cannot tell history from a second answer
    assert judge(q, Reply(NO_ANSWER, None, [])).stale is None
    assert "version" in SHOULD_ANSWER


class VersionModel:
    """TEST FAKE: answers from the chunk of one version (older or newer) and cites it."""

    def __init__(self, doc_id: str):
        self.doc_id = doc_id

    def complete(self, prompt: str) -> str:
        chunk_id, text = next((c, t) for c, t in _chunks_in(prompt) if c.startswith(f"{self.doc_id}#"))
        return f"{' '.join(text.split())} [{chunk_id}]"


@pytest.fixture(scope="module")
def small_index(world, tmp_path_factory):
    out = tmp_path_factory.mktemp("versions")
    write_corpus(list(world["new"].values()), out)
    return build_index(out, tokenizer=WordTokenizer(), embedder=FakeEmbedder())


class WordTokenizer:
    """TEST FAKE: one token per word (as in conftest.py)."""

    def spans(self, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in re.finditer(r"\S+", text)]


def test_a_fake_model_that_takes_the_older_version_is_wrong(world, small_index, capsys):
    for q in world["versions"]:
        older = measure_answers([q], through_answer(small_index, VersionModel(q["older"]), k=20,
                                                    min_keyword_score=None, trace=None), "answer")
        newer = measure_answers([q], through_answer(small_index, VersionModel(q["newer"]), k=20,
                                                    min_keyword_score=None, trace=None), "answer")
        assert older.count("right") == (0, 1) and older.count("stale") == (1, 1), q["id"]
        assert newer.count("right") == (1, 1) and newer.count("stale") == (0, 1), (q["id"], newer.outcomes[0].final)
    print(line(older.outcomes[0]))
    report(older)
    out = capsys.readouterr().out
    assert "STALE" in out and "older version: 1/1 version questions" in out
