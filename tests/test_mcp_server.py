"""MCP, lesson 15: one tool over the same answer function. The user comes from the environment (stdio)."""

from __future__ import annotations

import anyio
import pytest
from fake_index import fake_vector_index
from mcp import Client

from lab.rag import mcp_server
from lab.rag.answer import NO_ANSWER

PTO = "How many days of paid time off do I get per year?"


@pytest.fixture(scope="module")
def index(data_dir, local_model):
    return fake_vector_index(data_dir, local_model)


@pytest.fixture
def server(index, monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "_index", index)
    monkeypatch.setattr("lab.rag.answer.TRACE", tmp_path / "traces.jsonl")
    return mcp_server


def test_the_tool_function_answers_with_the_users_rights(server, monkeypatch):
    monkeypatch.setenv("LAB_USER", "tomas")
    result = server.search_documents("When is capital call 3 due?")
    assert "1 May 2026" in result["answer"] and "[mail-023-tomas#0000]" in result["answer"]
    monkeypatch.setenv("LAB_USER", "leo")  # F04: the mail is not in Leo's mailbox
    assert server.search_documents("When is capital call 3 due?")["answer"] == NO_ANSWER


def test_no_user_in_the_environment_means_no_answer_at_all(server, monkeypatch):
    monkeypatch.delenv("LAB_USER", raising=False)
    with pytest.raises(ValueError):
        server.search_documents("When is capital call 3 due?")


def test_a_client_sees_one_tool_and_can_call_it(server, monkeypatch):
    monkeypatch.setenv("LAB_USER", "kim")

    async def talk():
        async with Client(server.mcp) as client:  # in-process: no subprocess, the same protocol messages
            tools = await client.list_tools()
            result = await client.call_tool("search_documents", {"question": PTO})
            return tools, result

    tools, result = anyio.run(talk)
    assert [t.name for t in tools.tools] == ["search_documents"]
    assert tools.tools[0].input_schema["required"] == ["question"]
    assert not result.is_error and "27 days" in result.content[0].text
