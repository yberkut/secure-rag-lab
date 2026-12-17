"""LangChain and LangGraph next to the hand-made code, lesson 14: the same engine, another interface."""

from __future__ import annotations

import pytest
from fake_index import fake_vector_index
from langchain_core.documents import Document

from lab.rag.access import allowed_for, user
from lab.rag.agent import (
    FakeModel,
    Ledger,
    ToolCall,
    ledger_acl,
    ledger_path,
    make_tools,
    run_agent,
)
from lab.rag.answer import NO_ANSWER
from lab.rag.lc import OurRetriever, make_chain
from lab.rag.lc_graph import run_graph

PTO = "How many days of paid time off do I get per year?"


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


@pytest.fixture(scope="module")
def tools(index, data_dir):
    return make_tools(user("ruth"), index, Ledger(ledger_path(data_dir)), ledger_acl(data_dir))


def test_the_retriever_returns_the_same_top_k_as_our_search(index):
    kim = user("kim")
    docs = OurRetriever(index=index, who=kim, k=5).invoke(PTO)
    assert all(isinstance(d, Document) for d in docs)
    ours = index.hybrid(PTO, 5, allowed=allowed_for(index, kim))
    assert [d.metadata["chunk_id"] for d in docs] == [cid for cid, _ in ours]
    assert docs[0].metadata["title"] and "group_ids" in docs[0].metadata


def test_the_retriever_keeps_the_permission_filter(index):
    docs = OurRetriever(index=index, who=user("kim"), k=10).invoke("What is Mara Lindqvist's salary?")
    assert not [d for d in docs if d.metadata["chunk_id"].startswith("compensation-2026")]


def test_the_chain_answers_with_a_citation(index):
    answer = make_chain(OurRetriever(index=index, who=user("kim"), k=5)).invoke(PTO)
    assert "27 days" in answer and "[employee-handbook#0000]" in answer


def test_the_graph_gives_the_same_answer_and_messages_as_the_hand_made_loop(tools):
    question = "How much did we invest in total in 2024?"
    by_hand, hand_messages = run_agent(question, tools, FakeModel(), log=lambda line: None)
    by_graph, graph_messages = run_graph(question, tools, FakeModel())
    assert by_hand == by_graph == "USD 43.5 million [deal-ledger]"
    assert graph_messages == hand_messages


class StubbornModel:
    """TEST FAKE: only calls tools, never answers."""

    def next_step(self, messages, tools):
        return ToolCall("count_deals", {"year": 2024})


def test_the_graph_stops_at_the_recursion_limit(tools):
    assert run_graph("anything", tools, StubbornModel(), max_steps=3) == (NO_ANSWER, [])
