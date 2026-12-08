"""Permissions, lesson 10: the filter goes into the search, before the ranking (requirements N1, Q3)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from fake_index import fake_vector_index
from lab.rag.access import User, allowed_for, can_see, post_filter, three_ways, user
from lab.rag.chunk import Chunk
from lab.rag.embed import FakeEmbedder
from lab.rag.search import SearchIndex

GOLDEN = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "golden.yaml").read_text(encoding="utf-8"))
FORBIDDEN = [q for q in GOLDEN if q["type"] == "forbidden"]
MODES = ("keyword", "vector", "hybrid")


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


def chunk(chunk_id: str, groups=(), users=(), text="dividend") -> Chunk:
    return Chunk(chunk_id, chunk_id, "", tuple(groups), tuple(users), text)


def test_a_user_sees_a_chunk_by_group_or_by_name():
    kim = User("kim", frozenset({"analysts", "all-staff"}))
    assert can_see(chunk("memo", groups=["partners", "analysts"]), kim)
    assert can_see(chunk("mail", users=["kim"]), kim)  # her own mailbox
    assert not can_see(chunk("salaries", groups=["hr"], users=["mara"]), kim)
    assert not can_see(chunk("mail", users=["leo"]), kim)


def test_groups_come_from_the_made_up_world():
    assert user("ruth").groups == {"finance", "all-staff"}
    with pytest.raises(ValueError):
        user("mallory")


@pytest.mark.parametrize("question", FORBIDDEN, ids=[q["id"] for q in FORBIDDEN])
@pytest.mark.parametrize("mode", MODES)
def test_pre_filter_leaks_nothing_on_forbidden_questions(index, question, mode):
    who = user(question["asker"])
    hits = getattr(index, mode)(question["question"], 10, allowed=allowed_for(index, who))
    assert len(hits) == 10
    assert all(can_see(index.chunks[cid], who) for cid, _ in hits)
    assert not [cid for cid, _ in hits if index.chunks[cid].doc_id in question["sources"]]


def test_without_a_filter_the_forbidden_document_comes_first(index):
    salary = next(q for q in FORBIDDEN if q["asker"] == "kim")  # F01: "What is Mara Lindqvist's salary?"
    top = index.keyword(salary["question"], 1)[0][0]
    assert index.chunks[top].doc_id in salary["sources"]  # the test above is not passing by luck


def test_post_filter_returns_fewer_than_k(index):
    salary = next(q for q in FORBIDDEN if q["asker"] == "kim")
    ways = three_ways(index, salary["question"], user("kim"), k=5, mode="keyword")
    assert len(ways["no filter"]) == 5
    assert len(ways["post-filter"]) < 5  # forbidden chunks took the places; measured: 0 of 5
    assert len(ways["pre-filter"]) == 5  # the places go to the best chunks kim may see


def test_allowed_can_be_a_set_or_a_function():
    index = SearchIndex([chunk("a", text="dividend cut"), chunk("b", text="dividend paid")], FakeEmbedder())
    assert index.keyword("dividend", 5, allowed={"b"}) == index.keyword("dividend", 5, allowed=lambda cid: cid == "b")
    assert [cid for cid, _ in index.hybrid("dividend", 5, allowed={"b"})] == ["b"]
    assert index.vector("dividend", 5, allowed=set()) == []


def test_post_filter_keeps_the_order(index):
    hits = [("x", 3.0), ("y", 2.0)]
    small = SearchIndex([chunk("x", users=["kim"]), chunk("y", users=["leo"])], FakeEmbedder())
    assert post_filter(small, hits, user("kim")) == [("x", 3.0)]
