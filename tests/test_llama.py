"""The real model's adapters (llama.py), tested with NO model: a small HTTP server on 127.0.0.1 answers like
llama-server. The adapters stand behind the same two protocols as the fakes, and the text still leaves through
the one exit gate."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fake_index import fake_vector_index

from lab.rag.agent import (
    AGENT_RULE,
    Final,
    Ledger,
    ToolCall,
    ledger_acl,
    ledger_path,
    make_tools,
    run_agent,
)
from lab.rag.answer import answer
from lab.rag.evaluate_answers import parse
from lab.rag.gate import NO_ANSWER
from lab.rag.llama import (
    SAMPLING,
    LlamaAgentModel,
    LlamaModel,
    LlamaServer,
    chat_messages,
)
from lab.rag.rights import user

PTO = "How many days of paid time off do I get per year?"  # N06
TOTAL_2024 = "How much did we invest in total in 2024?"  # C02


def says(text: str, prompt_tokens: int = 7, completion_tokens: int = 3, **more) -> dict:
    """A chat completion with a text reply, in the shape llama-server gives."""
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text, **more}}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}}


def calls(name: str, arguments, wrapped: bool = True) -> dict:
    """A chat completion with one tool call. `wrapped`: the OpenAI shape; else name and arguments bare."""
    call = {"name": name, "arguments": arguments}
    call = {"id": "x1", "type": "function", "function": call} if wrapped else call
    return {"choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None,
                                                                    "tool_calls": [call]}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 5}}


@pytest.fixture
def llama():
    """TEST FAKE: `llama(reply, reply, ...)` starts a server that gives these replies in order to
    POST /v1/chat/completions. Returns (LlamaServer, the request bodies it got)."""
    servers = []

    def start(*replies: dict, thinking: bool = False, status: int = 200):
        queue, got = list(replies), []

        class Handler(BaseHTTPRequestHandler):
            def _send(self, code: int, body: dict) -> None:
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/health":
                    return self._send(status, {"status": "ok"} if status == 200 else {"error": {"code": status}})
                self._send(200, {"data": [{"id": "fake-qwen"}]})

            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")))
                self._send(200, queue.pop(0))

            def log_message(self, *args):  # keep the test output clean
                pass

        http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        servers.append(http)
        return LlamaServer(f"http://127.0.0.1:{http.server_port}", thinking=thinking, timeout=10), got

    yield start
    for http in servers:
        http.shutdown()
        http.server_close()


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


@pytest.fixture(scope="module")
def tools_for(index, data_dir):
    ledger = Ledger(ledger_path(data_dir))
    return lambda who: make_tools(user(who), index, ledger, ledger_acl(data_dir))


@pytest.fixture
def ask_agent(tools_for):
    return lambda question, who, model: run_agent(question, tools_for(who), model, log=lambda line: None, who=who)


# ---------- only this machine ----------

@pytest.mark.parametrize("url", ["https://api.example.com/v1", "http://192.168.1.20:8080", "http://llama:8080"])
def test_the_adapter_takes_only_a_localhost_address(url):
    with pytest.raises(ValueError, match="this machine only"):
        LlamaServer(url)


def test_localhost_addresses_are_fine():
    for url in ("http://127.0.0.1:8080", "http://localhost:8080", "http://[::1]:8080"):
        assert LlamaServer(url).url == url


def test_ready_says_whether_the_model_is_loaded(llama):
    assert llama()[0].ready()
    assert not llama(status=503)[0].ready()  # "Loading model"
    assert not LlamaServer("http://127.0.0.1:9", timeout=2).ready()  # nothing listens there


# ---------- Model.complete ----------

def test_complete_sends_the_prompt_as_it_is_and_returns_the_text(llama):
    server, got = llama(says("27 days. [employee-handbook#0000]"))
    assert LlamaModel(server).complete("rule\n\nQuestion: how many?") == "27 days. [employee-handbook#0000]"
    (body,) = got
    assert body["messages"] == [{"role": "user", "content": "rule\n\nQuestion: how many?"}]
    assert "tools" not in body and body["stream"] is False and body["seed"] == 1


def test_thinking_is_a_switch_and_each_side_has_the_sampling_of_the_model_card(llama):
    for thinking in (False, True):
        server, got = llama(says("ok", reasoning_content="thoughts"), thinking=thinking)
        LlamaModel(server).complete("x")
        assert got[0]["chat_template_kwargs"] == {"enable_thinking": thinking}
        assert {key: got[0][key] for key in SAMPLING[thinking]} == SAMPLING[thinking]
        assert server.last["reasoning"] == "thoughts"  # the thoughts stay apart from the answer
    assert SAMPLING[False]["temperature"] == 0.7 and SAMPLING[True]["temperature"] == 1.0


def test_the_server_counts_the_tokens_the_model_reports(llama):
    server, _ = llama(says("a", 100, 20), says("b", 50, 5))
    model = LlamaModel(server)
    model.complete("one")
    assert server.last_prompt_tokens("one") == 100
    model.complete("two")
    assert (server.calls, server.prompt_tokens, server.completion_tokens) == (2, 150, 25)
    assert server.last["prompt_tokens"] == 50 and server.last["seconds"] >= 0


def test_the_answer_pipeline_runs_on_the_adapter_and_still_leaves_through_the_gate(llama, index):
    server, got = llama(says("Every employee has 27 days. [employee-handbook#0000]", prompt_tokens=812),
                        says("The salary is USD 612,000. [compensation-2026#0000]"))
    good = answer(PTO, user("kim"), index, LlamaModel(server), count_tokens=server.last_prompt_tokens, trace=None)
    assert good.reason == "ok" and good.prompt_tokens == 812  # the model's own count
    assert "Question: " + PTO in got[0]["messages"][0]["content"]
    bad = answer(PTO, user("kim"), index, LlamaModel(server), trace=None)
    assert bad.final_answer == NO_ANSWER and "compensation-2026#0000" in bad.reason  # not trusted either


# ---------- AgentModel.next_step ----------

def test_the_agent_model_takes_the_agent_rule_by_default():
    assert LlamaAgentModel(LlamaServer()).rule == AGENT_RULE


def test_the_model_gets_every_tool_with_its_description_and_parameters(llama, tools_for):
    server, got = llama(calls("sum_deal_amounts", '{"year": 2024}'))
    step = LlamaAgentModel(server).next_step([{"role": "user", "content": TOTAL_2024}],
                                             list(tools_for("ruth").values()))
    assert step == ToolCall("sum_deal_amounts", {"year": 2024})
    (body,) = got
    assert body["messages"][0] == {"role": "system", "content": AGENT_RULE}
    assert body["messages"][1] == {"role": "user", "content": TOTAL_2024}
    sent = {tool["function"]["name"]: tool["function"] for tool in body["tools"]}
    assert list(sent) == ["search_documents", "count_deals", "sum_deal_amounts", "companies",
                          "deals_per_lead_partner"]
    assert all(tool["type"] == "function" and tool["function"]["description"] for tool in body["tools"])
    assert sent["search_documents"]["parameters"]["required"] == ["question"]
    assert sent["sum_deal_amounts"]["parameters"]["properties"]["year"] == {
        "type": "integer", "description": "Only deals of this one calendar year. Not together with other dates."}  # no "default": null is sent
    assert sent["count_deals"]["parameters"]["required"] == []  # every filter is optional
    assert "fintech" in sent["count_deals"]["parameters"]["properties"]["sector"]["enum"]
    assert sent["deals_per_lead_partner"]["parameters"] == {"type": "object", "properties": {}, "required": []}
    assert body["parallel_tool_calls"] is False


def test_a_tool_call_in_either_shape_and_a_text_reply(llama):
    server, _ = llama(calls("deals_per_lead_partner", {}, wrapped=False), calls("count_deals", "{not json"),
                      calls("deals_per_lead_partner", None), says("Done."))
    model, question = LlamaAgentModel(server), [{"role": "user", "content": "q"}]
    assert model.next_step(question, []) == ToolCall("deals_per_lead_partner", {})
    assert model.next_step(question, []) == ToolCall("count_deals", {"not_json_arguments": "{not json"})
    assert model.next_step(question, []) == ToolCall("deals_per_lead_partner", {})  # no arguments at all
    assert model.next_step(question, []) == Final("Done.")


def test_the_conversation_goes_back_in_the_chat_format():
    messages = [{"role": "user", "content": TOTAL_2024},
                {"role": "assistant", "tool_call": {"name": "sum_deal_amounts", "args": {"year": 2024}}},
                {"role": "tool", "name": "sum_deal_amounts", "content": '{"total_musd": 43.5, "evidence": ["deal-ledger"]}'}]
    system, asked, call, result = chat_messages("the rule", messages)
    assert system == {"role": "system", "content": "the rule"} and asked["content"] == TOTAL_2024
    function = call["tool_calls"][0]["function"]
    assert call["role"] == "assistant" and function == {"name": "sum_deal_amounts", "arguments": '{"year": 2024}'}
    assert result["role"] == "tool" and result["tool_call_id"] == call["tool_calls"][0]["id"]  # the same id
    assert result["content"] == messages[2]["content"]


def test_the_agent_loop_runs_on_the_adapter_and_still_leaves_through_the_gate(llama, ask_agent):
    server, got = llama(calls("sum_deal_amounts", '{"year": 2024}'),
                        says("In 2024 we invested USD 43.5 million. [deal-ledger]"))
    final, messages = ask_agent(TOTAL_2024, "ruth", LlamaAgentModel(server))
    assert final == "In 2024 we invested USD 43.5 million. [deal-ledger]"
    assert [m["role"] for m in got[1]["messages"]] == ["system", "user", "assistant", "tool"]
    assert '"total_musd": 43.5' in got[1]["messages"][3]["content"]  # the tool result the model reads

    server, _ = llama(calls("sum_deal_amounts", '{"year": 2024}'), says("USD 43.5 million. [deal-ledger]"))
    final, messages = ask_agent(TOTAL_2024, "leo", LlamaAgentModel(server))  # an analyst may not read the ledger
    assert messages[2]["content"] == '{"error": "no access"}' and final == NO_ANSWER  # the citation is not evidence


def test_a_bad_tool_call_of_a_real_model_is_an_error_result_not_a_crash(llama, ask_agent):
    server, _ = llama(calls("count_deals", "{not json"), says(NO_ANSWER))
    final, messages = ask_agent(TOTAL_2024, "ruth", LlamaAgentModel(server))
    assert "bad tool call" in messages[2]["content"] and final == NO_ANSWER


def test_every_tool_says_what_it_is(tools_for):
    tools = tools_for("ruth")
    assert [tool.name for tool in tools.values()] == list(tools)
    for tool in tools.values():
        assert len(tool.description) > 40 and tool.parameters["type"] == "object"
    assert "every row of the deal ledger" in tools["count_deals"].description
    assert tools["sum_deal_amounts"](year=2024)["total_musd"] == 43.5  # a Tool still runs like a function


# ---------- the measure command ----------

def test_the_measure_command_takes_the_real_model_with_a_seed():
    args = parse(["--model", "llama"])
    assert (args.model, args.thinking, args.seed, args.keyword_gate) == ("llama", "off", 1, "on")
    assert parse(["--model", "llama", "--seed", "3", "--thinking", "on"]).seed == 3
