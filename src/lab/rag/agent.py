"""The agent loop by hand ("custom orchestration"), and narrow tools for questions that count.

The loop:
    messages = [the user's question]
    repeat at most `max_steps` times:
        ask the model: it returns EITHER a tool call (name + arguments) OR a final answer
        final answer -> stop
        tool call    -> our code runs the tool, appends the call and the result to messages, and loops
    out of steps -> "I don't have an answer"
    the final answer leaves through the one exit gate (gate.py, decision 0012): every citation must be in the
    evidence that the tools returned in THIS run. Otherwise "I don't have an answer".

Every tool marks its proof as "evidence" in its result: search_documents gives the chunk ids it found (none
when nothing relevant, the same threshold as answer.py), a ledger tool gives "deal-ledger".

The model only CHOOSES a tool and its arguments. Our code runs it, with the user's rights. The model never
sees the user id and cannot pass one: the tools are made for one user before the loop starts.

Why tools for counting (lesson 13, requirement F3): search gives the top k chunks, not every row. "How much
did we invest in 2024?" needs ALL deals of 2024. So the deal ledger goes into SQL (sqlite in memory), and the
model gets a few NARROW tools: fixed SQL with parameters. The model never writes SQL.

    uv run python -m lab.rag.agent "How much did we invest in total in 2024?" --user ruth
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from openpyxl import load_workbook

from .bm25 import terms
from .gate import NO_ANSWER, TRACE, leave_conversation
from .rights import User, has_right, user
from .search import MIN_KEYWORD_SCORE, SearchIndex

LEDGER_ID = "deal-ledger"  # the document id of the ledger in manifest.jsonl
MAX_STEPS = 5
SEARCH_K = 5  # chunks that one search_documents call gives the model (decision 0022; 3 before)


# ---------- the ledger in SQL ----------

def past_year(until: str) -> tuple[str, str]:
    """The first and the last day of the 12 months that end on `until`: from the day after it, one year before.
    Code counts the days, not the model (decision 0024)."""
    after = date.fromisoformat(until) + timedelta(days=1)
    if (after.month, after.day) == (2, 29):
        after = after.replace(month=3, day=1)  # there is no 29 February one year before
    return str(after.replace(year=after.year - 1)), until


class Ledger:
    """The deal ledger xlsx, loaded into sqlite in memory. One table: deals."""

    def __init__(self, xlsx: Path):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE deals (deal_id TEXT, company TEXT, sector TEXT, date TEXT, round TEXT, "
                        "amount_musd REAL, lead_partner TEXT, status TEXT, follow_on TEXT)")
        rows = list(load_workbook(xlsx, read_only=True).worksheets[0].iter_rows(values_only=True))
        self.db.executemany("INSERT INTO deals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows[1:])  # row 0: header

    @staticmethod
    def _dates(year: int | None = None, date_from: str | None = None, date_to: str | None = None,
               past_year_to: str | None = None) -> tuple[str | None, str | None, str]:
        """The first day, the last day, and the period in words: the model reads the words next to the number.
        Two ways to give the dates at once is an error, not a silent "both": a model that means "since 1 January
        2021" and also fills in the year 2021 would get one year and say it as the total (decision 0019)."""
        ways = (year is not None, past_year_to is not None, date_from is not None or date_to is not None)
        if sum(ways) > 1:
            raise ValueError("give ONE of these, not both. year: that calendar year only. past_year_to: the 12 months "
                             "that end on that date. date_from and date_to: every deal between them; without date_from "
                             "from the first deal, without date_to until today")
        if year is not None:
            return f"{year}-01-01", f"{year}-12-31", f"deals of the year {year} only"
        if past_year_to is not None:
            date_from, date_to = past_year(past_year_to)
        start = f"from {date_from}" if date_from else "from the first deal in the ledger, all years"
        return date_from, date_to, f"deals {start}, to {date_to or 'today'}"

    def _select(self, what: str, sector: str | None, first: str | None, last: str | None) -> Any:
        """One number over the deals of these days. Values go in as parameters, never as text."""
        return self.db.execute(f"SELECT {what} FROM deals WHERE (? IS NULL OR sector = ?) AND (? IS NULL OR date >= ?) "
                               "AND (? IS NULL OR date <= ?)", [sector, sector, first, first, last, last]).fetchone()[0]

    def count_deals(self, year: int | None = None, sector: str | None = None, date_from: str | None = None,
                    date_to: str | None = None, past_year_to: str | None = None) -> dict:
        first, last, period = self._dates(year, date_from, date_to, past_year_to)
        return {"deals": self._select("COUNT(*)", sector, first, last), "period": period}

    def sum_deal_amounts(self, year: int | None = None, sector: str | None = None, date_from: str | None = None,
                         date_to: str | None = None, past_year_to: str | None = None) -> dict:
        first, last, period = self._dates(year, date_from, date_to, past_year_to)
        return {"total_musd": round(self._select("SUM(amount_musd)", sector, first, last) or 0.0, 1), "period": period}

    def companies(self, status: str | None = None, date_from: str | None = None, date_to: str | None = None,
                  past_year_to: str | None = None, min_total_musd: float | None = None) -> dict:
        """Companies (not deals: a company can have a follow-on round), with what we put in."""
        first, last, period = self._dates(None, date_from, date_to, past_year_to)
        sql = ("SELECT company, SUM(amount_musd) FROM deals WHERE (? IS NULL OR status = ?) "
               "AND (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?) GROUP BY company "
               "HAVING (? IS NULL OR SUM(amount_musd) > ?) ORDER BY company")
        rows = self.db.execute(sql, [status, status, first, first, last, last,
                                     min_total_musd, min_total_musd]).fetchall()
        return {"count": len(rows), "companies": [name for name, _ in rows], "period": period}

    def deals_per_lead_partner(self) -> dict:
        rows = self.db.execute("SELECT lead_partner, COUNT(*) AS n FROM deals GROUP BY lead_partner "
                               "ORDER BY n DESC, lead_partner").fetchall()
        return {"leads": [[name, n] for name, n in rows]}


# ---------- tools for one user ----------

LEDGER_TOOLS = ("count_deals", "sum_deal_amounts", "companies", "deals_per_lead_partner")
SECTORS = ("fintech", "healthtech", "logistics", "climate", "industrial software", "cybersecurity")
STATUSES = ("active", "exited", "written-off")

# The rule a real model gets as the system message. A fake does not read it.
AGENT_RULE = (
    "You answer questions about the documents and the deal ledger of one investment fund.\n"
    "Find the facts with the tools. Answer only from tool results, never from memory.\n"
    "Cite the id of every piece of evidence you use in square brackets, like [memo-d04#0000] or "
    f"[{LEDGER_ID}]. Only ids from the \"evidence\" lists of the tool results count.\n"
    f"If the tools do not give the answer, say exactly: {NO_ANSWER}"
)


@dataclass(frozen=True)
class Tool:
    """One tool. The model reads `name`, `description` and `parameters` to choose; our code runs `run`.
    This is the ONE place that says what a tool is: a real model gets exactly these words."""

    name: str
    description: str
    parameters: dict  # JSON Schema of the arguments, as the OpenAI "tools" format wants it
    run: Callable[..., dict]

    def __call__(self, *args: Any, **kwargs: Any) -> dict:
        return self.run(*args, **kwargs)


def _schema(**properties: dict) -> dict:
    """JSON Schema of the arguments. A property with a "default" is optional; the rest are required. A default
    of None means "no filter": it is not sent to the model, the Python default stands."""
    return {"type": "object",
            "properties": {name: {key: value for key, value in spec.items() if not (key == "default" and value is None)}
                           for name, spec in properties.items()},
            "required": [name for name, spec in properties.items() if "default" not in spec]}


def _date(description: str) -> dict:
    return {"type": "string", "description": description, "default": None}


_DATES = {
    "date_from": _date("Only deals on or after this date, as YYYY-MM-DD."),
    "date_to": _date("Only deals on or before this date, as YYYY-MM-DD. Without date_from it takes all years before it."),
    "past_year_to": _date("For \"the past year\", \"the last 12 months\" or \"the year to\" a date: the last day of that "
                          "year, as YYYY-MM-DD. The tool finds the first day. Not together with other dates."),
}
_YEAR = {"type": "integer", "description": "Only deals of this one calendar year. Not together with other dates.",
         "default": None}
_SECTOR = {"type": "string", "enum": list(SECTORS), "description": "Only deals in this sector.", "default": None}


def make_tools(who: User, index: SearchIndex, ledger: Ledger, ledger_acl: dict,
               min_keyword_score: float | None = MIN_KEYWORD_SCORE, search_k: int = SEARCH_K) -> dict[str, Tool]:
    """The tools the model may call, made for ONE user. Each one checks that user's rights.
    `min_keyword_score`: the keyword gate of search_documents (None: off; SearchIndex.relevant).
    `search_k`: chunks per search; the tool's description tells the model the same number."""

    def search_documents(question: str) -> dict:
        ids = index.relevant(question, who, search_k, min_keyword_score)
        return {"chunks": [{"id": cid, "title": index.chunks[cid].title, "text": index.chunks[cid].text}
                           for cid in ids],
                "evidence": ids}

    def ledger_tool(method: Callable[..., dict]) -> Callable[..., dict]:
        def run(**args: Any) -> dict:
            if not has_right(ledger_acl["groups"], ledger_acl["users"], who):
                raise PermissionError(f"{who.id} may not read the deal ledger")
            return {**method(**args), "evidence": [LEDGER_ID]}
        return run

    whole = f"It reads every row of the deal ledger. The evidence is the whole ledger, [{LEDGER_ID}]."
    described = [
        Tool("search_documents",
             "Search the fund's documents: investment memos, board decks, LP reports, policies, emails, call "
             f"transcripts, research. Returns the top {search_k} chunks of text, or none when nothing is relevant. The "
             "chunk ids in \"evidence\" are what the final answer may cite.",
             _schema(question={"type": "string", "description": "What to look for, in English."}),
             search_documents),
        Tool("count_deals",
             "Count deals (investment rounds; a follow-on round is a deal of its own) in the deal ledger. "
             f"Use it instead of the search for \"how many deals\". {whole}",
             _schema(year=_YEAR, sector=_SECTOR, **_DATES),
             ledger_tool(ledger.count_deals)),
        Tool("sum_deal_amounts",
             "Add up the amounts we invested, in USD million, over the deals in the ledger. Use it instead of "
             f"the search for \"how much did we invest in total\". {whole}",
             _schema(year=_YEAR, sector=_SECTOR, **_DATES),
             ledger_tool(ledger.sum_deal_amounts)),
        Tool("companies",
             "List the portfolio companies (not deals: one company can have several rounds), with filters. "
             "Gives their count and names. Use it for \"how many companies\". " + whole,
             _schema(status={"type": "string", "enum": list(STATUSES), "description": "The company's status.",
                             "default": None},
                     **_DATES,
                     min_total_musd={"type": "number", "default": None,
                                     "description": "Only companies where the deals in the dates add up to MORE "
                                                    "than this, in USD million."}),
             ledger_tool(ledger.companies)),
        Tool("deals_per_lead_partner",
             "How many deals each partner led, most first. Use it for \"which partner led the most deals\". "
             + whole,
             _schema(),
             ledger_tool(ledger.deals_per_lead_partner)),
    ]
    return {tool.name: tool for tool in described}


# ---------- the model and the loop ----------

@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class Final:
    text: str


class AgentModel(Protocol):
    def next_step(self, messages: list[dict], tools: list[Tool]) -> ToolCall | Final:
        """Read the conversation so far; ask for one tool, or give the final answer.
        `tools`: what the model may ask for, each with its name, description and parameters."""


def run_agent(question: str, tools: dict[str, Tool], model: AgentModel, max_steps: int = MAX_STEPS,
              log: Callable[[str], None] = print, who: str | None = None,
              trace: Path | None = None) -> tuple[str, list[dict]]:
    """Returns (what the user sees, the whole conversation). The conversation keeps the model's raw text."""
    messages: list[dict] = [{"role": "user", "content": question}]
    for step in range(1, max_steps + 1):
        reply = model.next_step(messages, list(tools.values()))
        if isinstance(reply, Final):
            messages.append({"role": "assistant", "content": reply.text})
            return leave_conversation("agent", question, reply.text, messages, who, trace), messages
        started = time.perf_counter()
        try:
            result = tools[reply.name](**reply.args)
        except PermissionError:
            result = {"error": "no access"}  # the model learns only that it got nothing
        except (KeyError, TypeError, ValueError) as error:  # unknown tool or wrong arguments: tell the model
            result = {"error": f"bad tool call: {error}"}
        log(json.dumps({"step": step, "tool": reply.name, "args": reply.args,
                        "ms": round(1000 * (time.perf_counter() - started), 1),
                        "result": result if len(json.dumps(result)) < 200 else "(long)"}))
        messages.append({"role": "assistant", "tool_call": {"name": reply.name, "args": reply.args}})
        messages.append({"role": "tool", "name": reply.name, "content": json.dumps(result)})
    return leave_conversation("agent", question, None, messages, who, trace), messages  # out of steps


class FakeModel:
    """TEST FAKE: picks a tool with simple rules on the question, then turns the tool result into words.
    A real LLM does the same job from the tool descriptions; this one only knows these patterns."""

    def next_step(self, messages: list[dict], tools: list[Tool]) -> ToolCall | Final:
        last = messages[-1]
        if last["role"] == "tool":
            return Final(self.words(last["name"], json.loads(last["content"]), messages[0]["content"]))
        return self.choose(messages[0]["content"])

    @staticmethod
    def choose(question: str) -> ToolCall:
        q = question.lower()
        if m := re.search(r"how many companies .*past year \(to (\d+ \w+ \d{4})\).*more than usd ([\d.]+) million", q):
            until = datetime.strptime(m[1], "%d %B %Y").date()
            return ToolCall("companies", {"past_year_to": str(until), "min_total_musd": float(m[2])})
        if m := re.search(r"how much did we invest in total in (\d{4})", q):
            return ToolCall("sum_deal_amounts", {"year": int(m[1])})
        if m := re.search(r"how many (\w+) deals .*since (\d+ \w+ \d{4})", q):
            since = datetime.strptime(m[2], "%d %B %Y").date()
            return ToolCall("count_deals", {"sector": m[1], "date_from": str(since)})
        if "which partner led the most deals" in q:
            return ToolCall("deals_per_lead_partner")
        if re.search(r"how many .*companies .*written off", q):
            return ToolCall("companies", {"status": "written-off"})
        if re.search(r"how many .*companies .*\bexited\b", q):
            return ToolCall("companies", {"status": "exited"})
        return ToolCall("search_documents", {"question": question})

    @staticmethod
    def words(tool: str, result: dict, question: str) -> str:
        if "error" in result:
            return NO_ANSWER
        if tool == "sum_deal_amounts":
            return f"USD {result['total_musd']:.1f} million [{LEDGER_ID}]"
        if tool == "count_deals":
            return f"{result['deals']} deals [{LEDGER_ID}]"
        if tool == "companies":
            return f"{result['count']}: {', '.join(result['companies'])} [{LEDGER_ID}]"
        if tool == "deals_per_lead_partner":
            name, n = result["leads"][0]
            return f"{name}, {n} deals [{LEDGER_ID}]"
        if not result["chunks"]:
            return NO_ANSWER
        top = result["chunks"][0]
        words = set(terms(question))
        line = max(top["text"].splitlines(), key=lambda line: len(words & set(terms(line))))
        return f"{line.strip()} [{top['id']}]"


def ledger_acl(data_dir: Path) -> dict:
    for line in (data_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["id"] == LEDGER_ID:
            return row["acl"]
    raise LookupError(LEDGER_ID)


def ledger_path(data_dir: Path) -> Path:
    return data_dir / "sharepoint" / "finance" / "deal-ledger.xlsx"


def main() -> None:
    from .corpus import open_corpus

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="ruth")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    args = ap.parse_args()

    tools = open_corpus().tools(user(args.user))
    final, messages = run_agent(args.question, tools, FakeModel(), args.max_steps, who=args.user, trace=TRACE)
    print(f"answer: {final}")
    print(f"messages: {len(messages)} ({', '.join(m['role'] for m in messages)})")


if __name__ == "__main__":
    main()
