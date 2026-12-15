"""The real model: llama-server on THIS machine, behind the two protocols that the fakes stand behind.

    server = LlamaServer()                      # http://127.0.0.1:8080, thinking off, seed 1
    LlamaModel(server)                          # Model.complete(prompt) -> str             (answer.py)
    LlamaAgentModel(server)                     # AgentModel.next_step(messages, tools)     (agent.py)

Nothing after the model changes: `answer` and `run_agent` still leave through the one exit gate (gate.py).
The model is not trusted more than a fake (decision 0007).

ONLY this machine: `LlamaServer` takes a localhost address and nothing else, and it ignores any proxy from the
environment. No text of the corpus goes to another host (rule 4 of the project: no single cloud).

How it talks to llama-server (llama.cpp server README and function calling docs):
    POST /v1/chat/completions   the OpenAI chat format. Tools go as "tools": name, description, parameters.
    thinking                    "chat_template_kwargs": {"enable_thinking": true | false}. The thoughts come
                                back in `reasoning_content`, apart from the answer in `content`.
    sampling                    the two sets of the model card: one with thinking, one without
    seed                        the same seed gives the same text; another seed shows the noise
    tokens                      the server counts them itself: `usage.prompt_tokens`, `completion_tokens`.
                                So no tokenizer of the model is needed here.
The server is started apart from this code, in a container (the command is in the README).

SIMPLIFICATION: one request at a time, no streaming, no retry. A measure wants the plain time of one answer.
"""

from __future__ import annotations

import json
import time
import urllib.request
from urllib.parse import urlsplit

from .agent import AGENT_RULE, Final, Tool, ToolCall

URL = "http://127.0.0.1:8080"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
# Sampling as the model card says (Qwen/Qwen4-35B-A3B): key = thinking on?
SAMPLING = {
    True: {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
    False: {"temperature": 0.7, "top_p": 0.80, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
}
MAX_TOKENS = {True: 8192, False: 1024}  # the most one reply may take; thoughts count too


class LlamaServer:
    """One llama-server on this machine. It counts what the model spent: `prompt_tokens` and
    `completion_tokens` are running totals over all calls; `last` holds the numbers of the last call."""

    def __init__(self, url: str = URL, thinking: bool = False, seed: int = 1, timeout: float = 3600.0,
                 max_tokens: int | None = None):
        if urlsplit(url).hostname not in LOCAL_HOSTS:
            raise ValueError(f"the model runs on this machine only; not a localhost address: {url}")
        self.url, self.thinking, self.seed, self.timeout = url.rstrip("/"), thinking, seed, timeout
        self.max_tokens = max_tokens or MAX_TOKENS[thinking]
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open  # never a proxy
        self.calls = self.prompt_tokens = self.completion_tokens = 0
        self.last: dict = {}

    def _call(self, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.url + path, data, {"Content-Type": "application/json"})
        with self._open(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def ready(self) -> bool:
        """True when the model is loaded. While it loads, /health answers 503."""
        try:
            return self._call("/health").get("status") == "ok"
        except OSError:  # no server, or 503
            return False

    def model_name(self) -> str:
        """The name the server gives its model (its `--alias`, or the file name)."""
        return self._call("/v1/models")["data"][0]["id"]

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """One reply of the model: the `message` of the first choice."""
        body = {"messages": messages, "stream": False, "seed": self.seed, "max_tokens": self.max_tokens,
                "chat_template_kwargs": {"enable_thinking": self.thinking}, **SAMPLING[self.thinking]}
        if tools:
            body |= {"tools": tools, "parallel_tool_calls": False}  # the loop runs one tool per step
        started = time.perf_counter()
        reply = self._call("/v1/chat/completions", body)
        choice, usage = reply["choices"][0], reply.get("usage", {})
        self.last = {"seconds": round(time.perf_counter() - started, 2),
                     "prompt_tokens": usage.get("prompt_tokens", 0),
                     "completion_tokens": usage.get("completion_tokens", 0),
                     "finish_reason": choice.get("finish_reason"),
                     "reasoning": choice["message"].get("reasoning_content"),
                     "timings": reply.get("timings", {})}
        self.calls += 1
        self.prompt_tokens += self.last["prompt_tokens"]
        self.completion_tokens += self.last["completion_tokens"]
        return choice["message"]

    def last_prompt_tokens(self, prompt: str = "") -> int:
        """For `answer(count_tokens=...)`: the prompt tokens of the last call, as the model counted them."""
        return self.last.get("prompt_tokens", 0)


class LlamaModel:
    """`answer.Model`: the whole prompt (rule, chunks, question) goes as one user message."""

    def __init__(self, server: LlamaServer):
        self.server = server

    def complete(self, prompt: str) -> str:
        return self.server.chat([{"role": "user", "content": prompt}]).get("content") or ""


def tool_spec(tool: Tool) -> dict:
    """One tool in the OpenAI "tools" format: what the model reads."""
    return {"type": "function",
            "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters}}


def chat_messages(rule: str, messages: list[dict]) -> list[dict]:
    """The conversation of `run_agent` in the OpenAI chat format: the rule first, as the system message.
    A tool call and its result share an id, so the model knows which result answers which call."""
    out: list[dict] = [{"role": "system", "content": rule}]
    call_id = ""
    for number, message in enumerate(messages):
        if "tool_call" in message:
            call, call_id = message["tool_call"], f"call_{number}"
            out.append({"role": "assistant", "content": "", "tool_calls": [{
                "id": call_id, "type": "function",
                "function": {"name": call["name"], "arguments": json.dumps(call["args"], ensure_ascii=False)}}]})
        elif message["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": call_id, "name": message["name"],
                        "content": message["content"]})
        else:
            out.append({"role": message["role"], "content": message["content"]})
    return out


class LlamaAgentModel:
    """`agent.AgentModel`: the model sees every tool with its description and parameters, and answers with one
    tool call or with the final text."""

    def __init__(self, server: LlamaServer, rule: str = AGENT_RULE):
        self.server, self.rule = server, rule

    def next_step(self, messages: list[dict], tools: list[Tool]) -> ToolCall | Final:
        reply = self.server.chat(chat_messages(self.rule, messages), [tool_spec(tool) for tool in tools])
        if calls := reply.get("tool_calls"):
            call = calls[0].get("function", calls[0])  # llama-server can also give name and arguments unwrapped
            return ToolCall(call["name"], _arguments(call.get("arguments")))
        return Final(reply.get("content") or "")


def _arguments(raw) -> dict:
    """The arguments of a tool call: a JSON object, as text or already parsed. Anything else becomes one
    argument that no tool has, so the loop tells the model "bad tool call" and does not crash. No arguments
    at all (None or "") is an empty object: a tool with no parameters."""
    if raw is None or raw == "":
        return {}
    try:
        args = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        args = None
    return args if isinstance(args, dict) else {"not_json_arguments": raw}
