"""A minimal MCP server with ONE tool, `search_documents`. MCP is one more channel to the same function.

"One API in the middle": the tool calls `answer.answer`, the same function the command line uses. So the
same pre-filter, the same checks before and after the model, the same trace line. The server adds nothing
to the logic; it only speaks the protocol (JSON-RPC over stdin/stdout here).

Identity, honestly:
    - Over stdio the server is a child process of the client (Claude Desktop, an IDE). There is no request
      header and no user token. The MCP authorization spec says stdio implementations "SHOULD NOT follow
      this specification, and instead retrieve credentials from the environment". So here the user comes
      from the environment variable LAB_USER, set by whoever starts the server. No LAB_USER: the tool fails.
      SIMPLIFICATION: LAB_USER is a name, not a credential. Anyone who starts the server can pick any name.
    - Over HTTP the spec says the client sends `Authorization: Bearer <access-token>` in every request, and
      the server MUST validate that the token was issued for it (audience). The user would then come from
      that validated token. Which claims carry the user id and the groups is not in the MCP spec; it depends
      on the identity provider. Not built here.
A stdio server must never print to stdout: stdout carries the protocol. Logs go to stderr.

    uv run python -m lab.rag.mcp_server          # waits for a client on stdin; see mcp_client.py
"""

from __future__ import annotations

import os

from mcp.server import MCPServer

from .answer import HonestModel, Model, answer
from .rights import user
from .search import SearchIndex

mcp = MCPServer("secure-rag-lab")
_index: SearchIndex | None = None  # loaded on the first call, then kept
MODEL: Model = HonestModel()  # TEST FAKE behind the Model protocol: no real LLM in this lab


def current_index() -> SearchIndex:
    global _index
    if _index is None:
        from .corpus import open_corpus
        _index = open_corpus().index
    return _index


@mcp.tool()
def search_documents(question: str) -> dict:
    """Answer a question from the fund's documents the current user may see. The answer cites chunk ids.
    If the documents do not hold the answer, it says: I don't have an answer."""
    user_id = os.environ.get("LAB_USER")
    if not user_id:
        raise ValueError("no user identity: start the server with LAB_USER set")
    result = answer(question, user(user_id), current_index(), MODEL)
    return {"answer": result.final_answer, "retrieved": result.retrieved}


if __name__ == "__main__":
    mcp.run(transport="stdio")
