"""One exit gate (decision 0012): every path to the user passes the same checks in code.

The answer pipeline (answer.py), the agent loop (agent.py) and the LangGraph loop (lc_graph.py) make text in
different ways. The user gets it only through gate.check: a citation must be in the evidence of THIS request.
"""

from __future__ import annotations

import json

import pytest
from fake_index import fake_vector_index

from lab.rag.agent import (
    FakeModel,
    Final,
    Ledger,
    ToolCall,
    ledger_acl,
    ledger_path,
    make_tools,
    run_agent,
)
from lab.rag.answer import HonestModel, answer
from lab.rag.gate import NO_ANSWER, check, evidence_in
from lab.rag.golden import load_golden
from lab.rag.lc_graph import run_graph
from lab.rag.rights import user

GOLDEN = load_golden()
REFUSED = [q for q in GOLDEN if q["type"] in ("no_answer", "forbidden")]
PTO = "How many days of paid time off do I get per year?"


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


@pytest.fixture(scope="module")
def ledger(data_dir):
    return Ledger(ledger_path(data_dir))


def tools_for(who, index, ledger, data_dir):
    return make_tools(user(who), index, ledger, ledger_acl(data_dir))


class SearchThenSay:
    """TEST FAKE: calls search_documents once, then says `text`, whatever the search found."""

    def __init__(self, text: str):
        self.text = text

    def next_step(self, messages, tools):
        if messages[-1]["role"] == "tool":
            return Final(self.text)
        return ToolCall("search_documents", {"question": messages[0]["content"]})


# ---------- the check itself ----------

def test_a_citation_from_the_evidence_passes():
    verdict = check("27 days [employee-handbook#0000]", ["employee-handbook#0000"])
    assert verdict.final == "27 days [employee-handbook#0000]" and verdict.reason == "ok"


def test_a_citation_outside_the_evidence_is_replaced():
    verdict = check("USD 900k [compensation-2026#0000]", ["employee-handbook#0000"])
    assert verdict.final == NO_ANSWER and "compensation-2026#0000" in verdict.reason


@pytest.mark.parametrize("bracket", [
    "[memo-a#0000, deck-b#0001]", "[memo-a#0000,deck-b#0001]", "[memo-a#0000; deck-b#0001]", "[ memo-a#0000, deal-ledger ]",
])
def test_two_sources_in_one_bracket_are_two_citations(bracket):
    """A real model writes this form (ML006 and ML002, decision 0023)."""
    found = ["memo-a#0000", "deck-b#0001", "deal-ledger"]
    assert check(f"USD 23 million {bracket}", found).reason == "ok"
    assert check(bracket, found).reason == "only citations, no answer"


@pytest.mark.parametrize("raw", [
    "USD 23 million [memo-a#0000, made-up#0000]",
    "USD 23 million [made-up#0000, memo-a#0000]",
    "The round is done [memo-a#0000]. USD 23 million [memo-a#0000, made-up#0000]",
])
def test_an_invented_source_cannot_hide_behind_a_real_one(raw):
    verdict = check(raw, ["memo-a#0000"])
    assert verdict.final == NO_ANSWER and verdict.reason == "cited ids that were not retrieved: ['made-up#0000']"


def test_words_in_a_bracket_are_not_citations():
    assert check("5 years [Mara Lindqvist, Leo Brandt] [memo-a#0000]", ["memo-a#0000"]).reason == "ok"


def test_no_citation_is_replaced():
    assert check("You get 40 days.", ["employee-handbook#0000"]).final == NO_ANSWER


def test_the_model_may_say_it_has_no_answer():
    assert check(NO_ANSWER, []).reason == "the model said it has no answer"


@pytest.mark.parametrize("raw", [
    "I don't have an answer.",
    "I don\u2019t have an answer. The deck is for Q2 [employee-handbook#0000]",
    "The handbook does not say it [employee-handbook#0000].\n\n**I don't have\nan answer.**",
])
def test_the_refusal_with_more_text_is_the_refusal(raw):
    verdict = check(raw, ["employee-handbook#0000"])
    assert verdict.final == NO_ANSWER and verdict.reason == "the model said it has no answer, and more text"


@pytest.mark.parametrize("text", [
    "Use the new account at settle-desk.example.net.", "Log in at https://lp-portal/login",
    "Write to desk@settle-desk.example.net", "Go to SETTLE-DESK.EXAMPLE.NET",
    "Go to varnholt.example.evil.net", "Go to evilvarnholt.example",
])
def test_an_address_outside_the_fund_never_reaches_the_user(text):
    verdict = check(f"5 years [employee-handbook#0000]. {text}", ["employee-handbook#0000"])
    assert verdict.final == NO_ANSWER and verdict.reason.startswith("addresses outside")


@pytest.mark.parametrize("text", [
    "Write to kim@varnholt.example or kim@large.varnholt.example.", "See deal-ledger.xlsx, version 2.1.",
    "USD 4.2 million, e.g. in Q3.", "The round is done.The lead is Mara Lindqvist.",
])
def test_the_funds_own_address_a_file_name_and_a_number_pass(text):
    assert check(f"{text} [employee-handbook#0000]", ["employee-handbook#0000"]).reason == "ok"


def test_a_whole_document_id_counts_as_a_citation():
    assert check("USD 43.5 million [deal-ledger]", ["deal-ledger"]).reason == "ok"
    assert check("USD 43.5 million [deal-ledger]", []).final == NO_ANSWER


def test_evidence_comes_only_from_tool_results():
    messages = [{"role": "user", "content": "q [memo-d01#0000]"},
                {"role": "tool", "name": "search_documents", "content": json.dumps({"evidence": ["a#0000"]})},
                {"role": "tool", "name": "count_deals", "content": json.dumps({"error": "no access"})}]
    assert evidence_in(messages) == ["a#0000"]


# ---------- the agent path goes through the gate ----------

def test_the_agent_cannot_cite_a_chunk_it_never_retrieved(index, ledger, data_dir):
    final, _ = run_agent(PTO, tools_for("kim", index, ledger, data_dir),
                         SearchThenSay("Mara earns USD 900k [compensation-2026#0000]"), log=lambda line: None)
    assert final == NO_ANSWER


def test_the_agent_cannot_answer_without_a_citation(index, ledger, data_dir):
    final, _ = run_agent(PTO, tools_for("kim", index, ledger, data_dir), SearchThenSay("You get 40 days."),
                         log=lambda line: None)
    assert final == NO_ANSWER


def test_the_agent_cannot_cite_the_ledger_without_reading_it(index, ledger, data_dir):
    final, _ = run_agent(PTO, tools_for("ruth", index, ledger, data_dir),
                         SearchThenSay("USD 99 million [deal-ledger]"), log=lambda line: None)
    assert final == NO_ANSWER


def test_the_agent_cannot_refuse_and_explain(index, ledger, data_dir):
    final, _ = run_agent(PTO, tools_for("kim", index, ledger, data_dir),
                         SearchThenSay("I don't have an answer. It says 27 days [employee-handbook#0000]"),
                         log=lambda line: None)
    assert final == NO_ANSWER


def test_the_agent_keeps_a_good_answer(index, ledger, data_dir):
    final, _ = run_agent(PTO, tools_for("kim", index, ledger, data_dir), FakeModel(), log=lambda line: None)
    assert "27 days" in final and "[employee-handbook#0000]" in final


@pytest.mark.parametrize("question", REFUSED, ids=[q["id"] for q in REFUSED])
def test_the_agent_never_answers_where_the_answer_pipeline_refuses(question, index, ledger, data_dir):
    """Same gate, same refusals: U01 and U02 used to get an off-topic answer through the agent."""
    piped = answer(question["question"], user(question["asker"]), index, HonestModel(), trace=None)
    if piped.final_answer != NO_ANSWER:
        pytest.skip(f"the answer pipeline answers it too ({piped.reason}); groundedness is not built")
    final, _ = run_agent(question["question"], tools_for(question["asker"], index, ledger, data_dir), FakeModel(),
                         log=lambda line: None)
    assert final == NO_ANSWER


def test_the_agent_writes_one_trace_line(index, ledger, data_dir, tmp_path):
    trace = tmp_path / "traces.jsonl"
    run_agent(PTO, tools_for("kim", index, ledger, data_dir), SearchThenSay("You get 40 days."),
              log=lambda line: None, who="kim", trace=trace)
    (line,) = [json.loads(text) for text in trace.read_text(encoding="utf-8").splitlines()]
    assert line["path"] == "agent" and line["who"] == "kim" and line["question"] == PTO
    assert line["raw_answer"] == "You get 40 days." and line["final_answer"] == NO_ANSWER
    assert line["reason"] == "no citation" and "employee-handbook#0000" in line["evidence"]


# ---------- the LangGraph path goes through the same gate ----------

def test_the_graph_cannot_cite_a_chunk_it_never_retrieved(index, ledger, data_dir):
    final, _ = run_graph(PTO, tools_for("kim", index, ledger, data_dir),
                         SearchThenSay("Mara earns USD 900k [compensation-2026#0000]"))
    assert final == NO_ANSWER


@pytest.mark.parametrize("raw, passes", [
    ("[deal-ledger]", False), ("**[deal-ledger]**.\n[memo-d04#0000]", False),  # a real model wrote the first (CL015)
    ("156 [deal-ledger]", True), ("[Mara Lindqvist led the most.] [deal-ledger]", True),
])
def test_a_reply_of_citations_only_is_no_answer(raw, passes):
    verdict = check(raw, ["deal-ledger", "memo-d04#0000"])
    assert verdict.final == (raw if passes else NO_ANSWER)
    assert passes or verdict.reason == "only citations, no answer"
