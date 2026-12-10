"""The agent loop by hand and narrow ledger tools, lesson 13 (requirements F3, Q4)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from fake_index import fake_vector_index
from lab.rag.access import user
from lab.rag.agent import FakeModel, Final, Ledger, ToolCall, ledger_acl, ledger_path, make_tools, run_agent
from lab.rag.answer import NO_ANSWER

GOLDEN = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "golden.yaml").read_text(encoding="utf-8"))
COUNTING = [q for q in GOLDEN if q["type"] == "count"]


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


@pytest.fixture(scope="module")
def ledger(data_dir):
    return Ledger(ledger_path(data_dir))


def tools_for(who, index, ledger, data_dir):
    return make_tools(user(who), index, ledger, ledger_acl(data_dir))


@pytest.mark.parametrize("question", COUNTING, ids=[q["id"] for q in COUNTING])
def test_counting_questions_get_the_exact_number_through_a_tool(question, index, ledger, data_dir):
    log: list[str] = []
    final, messages = run_agent(question["question"], tools_for(question["asker"], index, ledger, data_dir),
                                FakeModel(), log=log.append)
    assert all(text in final for text in question["must_contain"]), final
    assert len(log) == 1 and messages[1]["tool_call"]["name"] != "search_documents"  # a ledger tool, one step


def test_the_ledger_tools_count_companies_not_deals(ledger):
    assert ledger.count_deals()["deals"] > ledger.companies()["count"]  # follow-on rounds: two deals, one company


def test_the_ledger_tool_refuses_a_user_without_rights(index, ledger, data_dir):
    tools = tools_for("leo", index, ledger, data_dir)  # an analyst; the ledger is for partners and finance
    with pytest.raises(PermissionError):
        tools["sum_deal_amounts"](year=2024)
    log: list[str] = []
    final, _ = run_agent("How much did we invest in total in 2024?", tools, FakeModel(), log=log.append)
    assert final == NO_ANSWER
    assert '"error": "no access"' in log[0]


def test_other_questions_go_to_the_document_search(index, ledger, data_dir):
    final, messages = run_agent("How many days of paid time off do I get per year?",
                                tools_for("kim", index, ledger, data_dir), FakeModel(), log=lambda line: None)
    assert messages[1]["tool_call"]["name"] == "search_documents"
    assert "27 days" in final


class StubbornModel:
    """TEST FAKE: never gives a final answer, it only calls tools."""

    def next_step(self, messages, tool_names):
        return ToolCall("count_deals", {"year": 2024})


def test_the_loop_stops_after_max_steps(index, ledger, data_dir):
    log: list[str] = []
    final, messages = run_agent("anything", tools_for("ruth", index, ledger, data_dir), StubbornModel(),
                                max_steps=3, log=log.append)
    assert final == NO_ANSWER
    assert len(log) == 3  # one log line per tool call
    assert len(messages) == 1 + 3 * 2  # the question, then (call, result) for every step


class WrongToolModel:
    """TEST FAKE: calls a tool that does not exist, then gives up."""

    def next_step(self, messages, tool_names):
        return Final("gave up") if messages[-1]["role"] == "tool" else ToolCall("delete_everything")


def test_an_unknown_tool_is_an_error_result_not_a_crash(index, ledger, data_dir):
    final, messages = run_agent("x", tools_for("ruth", index, ledger, data_dir), WrongToolModel(),
                                log=lambda line: None)
    assert "bad tool call" in messages[2]["content"]
    # "gave up" has no citation: the exit gate (decision 0012) gives the user "I don't have an answer".
    # The conversation keeps the model's raw words.
    assert final == NO_ANSWER and messages[-1]["content"] == "gave up"
