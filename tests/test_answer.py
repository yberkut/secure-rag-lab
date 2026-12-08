"""Answers without made-up content, lesson 09: checks before and after the model (N2, N3, O4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from fake_index import fake_vector_index
from lab.rag.access import allowed_for, user
from lab.rag.answer import (NO_ANSWER, BadCitationModel, HonestModel, NoCitationModel, answer, build_prompt,
                            cited_ids)
from lab.rag.embed import FakeEmbedder
from lab.rag.search import SearchIndex

GOLDEN = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "golden.yaml").read_text(encoding="utf-8"))
PTO = "How many days of paid time off do I get per year?"


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


class SpyModel:
    """TEST FAKE: remembers whether it was called."""

    def __init__(self):
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        return HonestModel().complete(prompt)


def ask(index, question, who, model, **kw):
    return answer(question, user(who), index, model, trace=None, **kw)


def test_honest_model_answers_and_cites_a_retrieved_chunk(index):
    result = ask(index, PTO, "kim", HonestModel())
    assert result.reason == "ok"
    assert "27 days" in result.final_answer
    assert cited_ids(result.final_answer) == ["employee-handbook#0000"]
    assert "employee-handbook#0000" in result.retrieved


def test_a_citation_that_was_not_retrieved_is_replaced(index):
    result = ask(index, PTO, "kim", BadCitationModel())
    assert result.raw_answer and "612,000" in result.raw_answer
    assert result.final_answer == NO_ANSWER  # the made-up source never reaches the user


def test_an_answer_with_no_citation_is_replaced(index):
    result = ask(index, PTO, "kim", NoCitationModel())
    assert result.final_answer == NO_ANSWER and result.reason == "no citation"


def test_nothing_relevant_means_the_model_is_not_called(index):
    spy = SpyModel()
    result = ask(index, "What is Mara Lindqvist's salary?", "kim", spy)
    assert spy.calls == 0 and result.raw_answer is None and result.final_answer == NO_ANSWER


def test_no_chunk_at_all_means_the_model_is_not_called():
    spy = SpyModel()
    empty = SearchIndex([], FakeEmbedder())
    assert answer(PTO, user("kim"), empty, spy, trace=None).final_answer == NO_ANSWER
    assert spy.calls == 0


def test_the_keyword_gate_lets_every_normal_question_through(index):
    for q in (q for q in GOLDEN if q["type"] == "normal"):
        spy = SpyModel()
        ask(index, q["question"], q["asker"], spy)
        assert spy.calls == 1, q["id"]


@pytest.mark.parametrize("question", [q for q in GOLDEN if q["type"] == "forbidden"], ids=lambda q: q["id"])
def test_a_forbidden_question_gets_what_it_would_get_if_the_document_did_not_exist(index, question):
    """N3: the answer must not show that a secret document exists. With a pre-filter this holds by
    construction: the result is the same as on an index without any chunk the asker may not see."""
    who = user(question["asker"])
    visible = [index.chunks[cid] for cid in sorted(allowed_for(index, who), key=list(index.chunks).index)]
    only_visible = SearchIndex(visible, FakeEmbedder())
    full = ask(index, question["question"], question["asker"], HonestModel())
    trimmed = ask(only_visible, question["question"], question["asker"], HonestModel())
    assert full.final_answer == trimmed.final_answer
    assert not any(leak in full.final_answer for leak in question["leak"])


def test_the_prompt_has_the_rule_and_every_chunk_id(index):
    prompt = build_prompt(PTO, index, ["employee-handbook#0000", "mail-026-kim#0000"])
    assert f"say exactly: {NO_ANSWER}" in prompt
    assert "[employee-handbook#0000]" in prompt and "[mail-026-kim#0000]" in prompt


def test_one_trace_line_per_request(index, tmp_path):
    trace = tmp_path / "traces.jsonl"
    answer(PTO, user("kim"), index, HonestModel(), trace=trace)
    answer(PTO, user("kim"), index, NoCitationModel(), trace=trace)
    lines = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    assert {"who", "question", "retrieved", "prompt_tokens", "raw_answer", "final_answer"} <= lines[0].keys()
    assert lines[1]["raw_answer"] != lines[1]["final_answer"] == NO_ANSWER
