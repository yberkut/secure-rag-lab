"""The agent loop by hand and narrow ledger tools, lesson 13 (requirements F3, Q4)."""

from __future__ import annotations

import pytest
from fake_index import fake_vector_index

from lab.rag.agent import (
    LEDGER_ID,
    SEARCH_K,
    FakeModel,
    Final,
    Ledger,
    ToolCall,
    ledger_acl,
    ledger_path,
    make_tools,
    past_year,
    run_agent,
)
from lab.rag.answer import NO_ANSWER
from lab.rag.golden import load_golden
from lab.rag.rights import user

GOLDEN = load_golden()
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


def test_the_search_tool_gives_k_chunks_and_tells_the_model_that_number(index, ledger, data_dir):
    question = "How many days of paid time off do I get per year?"
    kim = user("kim")
    for k in (1, 4):
        search = make_tools(kim, index, ledger, ledger_acl(data_dir), search_k=k)["search_documents"]
        found = search(question=question)
        assert found["evidence"] == index.relevant(question, kim, k) == [c["id"] for c in found["chunks"]]
        assert len(found["evidence"]) == k and f"the top {k} chunks" in search.description
    served = make_tools(kim, index, ledger, ledger_acl(data_dir))["search_documents"]
    assert len(served(question=question)["evidence"]) == SEARCH_K


class StubbornModel:
    """TEST FAKE: never gives a final answer, it only calls tools."""

    def next_step(self, messages, tools):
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

    def next_step(self, messages, tools):
        return Final("gave up") if messages[-1]["role"] == "tool" else ToolCall("delete_everything")


def test_an_unknown_tool_is_an_error_result_not_a_crash(index, ledger, data_dir):
    final, messages = run_agent("x", tools_for("ruth", index, ledger, data_dir), WrongToolModel(),
                                log=lambda line: None)
    assert "bad tool call" in messages[2]["content"]
    # "gave up" has no citation: the exit gate (decision 0012) gives the user "I don't have an answer".
    # The conversation keeps the model's raw words.
    assert final == NO_ANSWER and messages[-1]["content"] == "gave up"


@pytest.mark.parametrize("name", ["count_deals", "sum_deal_amounts"])
def test_a_year_and_a_start_date_together_is_an_error_the_model_can_read(name, index, ledger, data_dir):
    """Decision 0019: a real model asked for "since 1 January 2021" with the year 2021 too, got one year and said it as
    the total."""

    class BothDates:
        """TEST FAKE: the wrong call first; after an error it drops the year."""

        def next_step(self, messages, tools):
            last = messages[-1]
            if last["role"] == "user":
                return ToolCall(name, {"year": 2024, "date_from": "2024-01-01"})
            if "error" in last["content"]:
                assert "not both" in last["content"]
                return ToolCall(name, {"date_from": "2024-01-01"})
            return Final(f"done [{LEDGER_ID}]")

    final, messages = run_agent("How many since 1 January 2024?", tools_for("ruth", index, ledger, data_dir),
                                BothDates(), log=lambda line: None)
    assert final == f"done [{LEDGER_ID}]" and '"period": "deals from 2024-01-01, to today"' in messages[-2]["content"]


@pytest.mark.parametrize("until, first", [
    ("2025-06-30", "2024-07-01"), ("2026-12-01", "2025-12-02"), ("2023-12-31", "2023-01-01"),
    ("2024-12-31", "2024-01-01"), ("2021-02-28", "2020-03-01"),  # a leap year is a year too
    ("2024-02-28", "2023-03-01"), ("2024-02-29", "2023-03-01"),  # there is no 29 February 2023
])
def test_the_past_year_is_the_twelve_months_that_end_on_a_date(until, first):
    assert past_year(until) == (first, until)


@pytest.mark.parametrize("name, number", [("count_deals", "deals"), ("sum_deal_amounts", "total_musd"),
                                          ("companies", "count")])
def test_code_finds_the_first_day_of_the_past_year(name, number, index, ledger, data_dir):
    """Decision 0024: the model gave an end date and no start date, and the tool counted all years."""
    tool = make_tools(user("ruth"), index, ledger, ledger_acl(data_dir))[name]
    asked, by_hand = tool(past_year_to="2024-06-30"), tool(date_from="2023-07-01", date_to="2024-06-30")
    assert 0 < asked[number] == by_hand[number] < tool(date_to="2024-06-30")[number]
    assert asked["period"] == by_hand["period"] == "deals from 2023-07-01, to 2024-06-30"
    assert "past_year_to" in tool.parameters["properties"]


@pytest.mark.parametrize("args", [
    {"year": 2024, "date_to": "2024-06-30"}, {"year": 2024, "past_year_to": "2024-06-30"},
    {"past_year_to": "2024-06-30", "date_from": "2024-01-01"}, {"past_year_to": "2024-06-30", "date_to": "2024-06-30"},
])
def test_two_ways_to_give_the_dates_is_an_error(args, ledger):
    for count in (ledger.count_deals, ledger.sum_deal_amounts):
        with pytest.raises(ValueError, match="give ONE of these"):
            count(**args)
    if "year" not in args:
        with pytest.raises(ValueError, match="give ONE of these"):
            ledger.companies(**args)


def test_a_calendar_year_is_the_same_as_its_first_and_last_day(ledger):
    dates = {"date_from": "2024-01-01", "date_to": "2024-12-31"}
    assert ledger.count_deals(year=2024)["deals"] == ledger.count_deals(**dates)["deals"] > 0
    assert ledger.sum_deal_amounts(year=2024)["total_musd"] == ledger.sum_deal_amounts(**dates)["total_musd"] > 0


def test_every_ledger_number_says_its_period(ledger):
    assert ledger.count_deals(year=2024)["period"] == "deals of the year 2024 only"
    assert ledger.companies(date_to="2025-06-30")["period"] == \
        "deals from the first deal in the ledger, all years, to 2025-06-30"
