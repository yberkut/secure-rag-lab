"""One exit gate (decision 0012): every path to the user passes the same checks in code.

The answer pipeline (answer.py), the agent loop (agent.py) and the LangGraph loop (lc_graph.py) make text in
different ways. The user gets it only through gate.check: a citation must be in the evidence of THIS request.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from fake_index import fake_vector_index
from lab.rag.access import user
from lab.rag.agent import FakeModel, Final, Ledger, ToolCall, ledger_acl, ledger_path, make_tools, run_agent
from lab.rag.answer import HonestModel, answer
from lab.rag.gate import NO_ANSWER, check, evidence_in
from lab.rag.lc_graph import run_graph

GOLDEN = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "golden.yaml").read_text(encoding="utf-8"))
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

    def next_step(self, messages, tool_names):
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


def test_no_citation_is_replaced():
    assert check("You get 40 days.", ["employee-handbook#0000"]).final == NO_ANSWER


def test_the_model_may_say_it_has_no_answer():
    assert check(NO_ANSWER, []).reason == "the model said it has no answer"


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
