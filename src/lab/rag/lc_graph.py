"""The agent loop of agent.py, as a LangGraph graph: two nodes and one conditional edge.

    START -> model --(the last message is a tool call)--> tools -> model -> ...
                   --(the last message is a final answer)--> END

Put it next to agent.run_agent:
    agent.py                        here
    messages = [question]           the graph state: {"messages": [...]}, a reducer appends new messages
    reply = model.next_step(...)    node "model"
    if Final: return                conditional edge `route`: END
    result = tools[name](**args)    node "tools"
    for step in range(max_steps)    recursion_limit in the config; going over it raises GraphRecursionError
The same FakeModel and the same tools (with the same user rights) run inside. Only the loop moved.

    uv run python -m lab.rag.lc_graph "How much did we invest in total in 2024?" --user ruth
"""

from __future__ import annotations

import argparse
import json
import operator
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from .agent import MAX_STEPS, AgentModel, Final
from .gate import NO_ANSWER, leave_conversation


class State(TypedDict):
    messages: Annotated[list[dict], operator.add]  # the reducer: what a node returns is ADDED to the list


def build_graph(tools: dict[str, Callable[..., Any]], model: AgentModel):
    def model_node(state: State) -> dict:
        reply = model.next_step(state["messages"], list(tools.values()))
        if isinstance(reply, Final):
            return {"messages": [{"role": "assistant", "content": reply.text}]}
        return {"messages": [{"role": "assistant", "tool_call": {"name": reply.name, "args": reply.args}}]}

    def tool_node(state: State) -> dict:
        call = state["messages"][-1]["tool_call"]
        try:
            result = tools[call["name"]](**call["args"])
        except PermissionError:
            result = {"error": "no access"}
        except (KeyError, TypeError, ValueError) as error:  # as in run_agent: the model reads what was wrong
            result = {"error": f"bad tool call: {error}"}
        return {"messages": [{"role": "tool", "name": call["name"], "content": json.dumps(result)}]}

    def route(state: State) -> str:
        return "tools" if "tool_call" in state["messages"][-1] else END

    graph = StateGraph(State)
    graph.add_node("model", model_node)
    graph.add_node("tools", tool_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route)
    graph.add_edge("tools", "model")
    return graph.compile()


def run_graph(question: str, tools: dict[str, Callable[..., Any]], model: AgentModel,
              max_steps: int = MAX_STEPS) -> tuple[str, list[dict]]:
    """max_steps tool calls = 2 graph steps each (model, tools), plus the last model step."""
    graph = build_graph(tools, model)
    try:
        state = graph.invoke({"messages": [{"role": "user", "content": question}]},
                             config={"recursion_limit": 2 * max_steps + 1})
    except GraphRecursionError:
        return NO_ANSWER, []
    # The same exit gate as the hand-made loop (gate.py, decision 0012).
    return leave_conversation("graph", question, state["messages"][-1]["content"], state["messages"]), \
        state["messages"]


def main() -> None:
    from .agent import FakeModel
    from .corpus import open_corpus
    from .rights import user

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="ruth")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    args = ap.parse_args()

    tools = open_corpus().tools(user(args.user))
    final, messages = run_graph(args.question, tools, FakeModel(), args.max_steps)
    for m in messages:
        print(f"  {m['role']:9} {m.get('tool_call') or m.get('content')}")
    print(f"answer: {final}")


if __name__ == "__main__":
    main()
