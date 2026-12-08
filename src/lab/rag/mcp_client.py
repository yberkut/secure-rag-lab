"""A tiny MCP client: start our server over stdio, list its tools, call search_documents once.

The client starts the server as a child process and sets LAB_USER in its environment. That is the only way
the server learns who the user is over stdio (see mcp_server.py).

    uv run python -m lab.rag.mcp_client "When is capital call 3 due?" --user tomas
    uv run python -m lab.rag.mcp_client "When is capital call 3 due?" --server lab.rag.my_mcp_server

`--server` names the Python module to start as the server. Use it to test a server you wrote yourself.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parents[3]


async def run(question: str, user_id: str, module: str = "lab.rag.mcp_server") -> None:
    server = StdioServerParameters(command=sys.executable, args=["-m", module],
                                   env={"LAB_USER": user_id}, cwd=ROOT)
    async with Client(server) as client:
        tools = await client.list_tools()
        for tool in tools.tools:
            print(f"tool: {tool.name}\n  description: {tool.description}\n  input schema: {tool.input_schema}")
        result = await client.call_tool("search_documents", {"question": question})
        print(f"\ncall as {user_id}: is_error={result.is_error}")
        for part in result.content:
            print(f"  {part.text}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="tomas")
    ap.add_argument("--server", default="lab.rag.mcp_server", help="module to start as the MCP server")
    args = ap.parse_args()
    asyncio.run(run(args.question, args.user, args.server))


if __name__ == "__main__":
    main()
