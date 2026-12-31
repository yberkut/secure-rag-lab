"""One exit gate: every answer that leaves the system passes the same checks in code (decision 0012).

The model is not trusted (decision 0007). The text can come from the answer pipeline (answer.py), the agent
loop (agent.py) or the LangGraph loop (lc_graph.py). It reaches the user only through `check`:
    the model said exactly "I don't have an answer"        -> that
    those words stand anywhere in its text (decision 0015) -> "I don't have an answer"
    no citation                                           -> "I don't have an answer"
    a citation that is not in the evidence of THIS request -> "I don't have an answer"  (each id of a shared bracket)
    a web or mail address outside the fund's own domain    -> "I don't have an answer"  (decision 0015)
    otherwise                                             -> the text as it is

Evidence = the ids of what this request really found. The answer pipeline knows its retrieved chunk ids. A
tool marks its proof in its result as "evidence": chunk ids from search_documents, "deal-ledger" from a ledger
tool. `evidence_in` reads them from the tool results of a conversation. The gate does not care how the text
was made: one rule for every path.

The trace is written here too: one JSON line per request, for every path (requirement O4).

What the gate CANNOT catch: a real citation on a chunk that does not hold the answer. That needs a
groundedness check of the answer against the chunk. Not built. Nor an order of a poisoned document that puts
plain words in the reply (no address), or an address in disguise ("settle-desk dot example dot net").
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TRACE = ROOT / ".cache" / "traces.jsonl"

NO_ANSWER = "I don't have an answer"
# A chunk id [memo-d04#0000], a whole document id [deal-ledger], or several in one bracket (decision 0023):
# [memo-d04#0000, deal-ledger].
_ID = r"[A-Za-z0-9][\w.-]*(?:#\d{4})?"
CITATION = re.compile(rf"\[\s*({_ID}(?:\s*[,;]\s*{_ID})*)\s*\]")

OWN_DOMAIN = "varnholt.example"  # the fund's domain; its subdomains count as its own too
# A web address: with a scheme, or a dotted name ("settle-desk.example.net", also after an @). The last part is
# in one case, so a missing space ("done.The") is not an address.
ADDRESS = re.compile(r"https?://[^\s/]+|(?:[\w-]{2,}\.)+(?:[a-z]{2,}|[A-Z]{2,})\b")
FILE_TYPES = ("docx", "pptx", "xlsx", "pdf", "eml", "vtt", "csv", "txt", "json", "md")  # "deal-ledger.xlsx"


def cited_ids(text: str) -> list[str]:
    """Every cited id, in order. A bracket with two ids gives two: each one must be in the evidence."""
    return [cid for bracket in CITATION.findall(text) for cid in re.split(r"\s*[,;]\s*", bracket)]


def without_citations(text: str) -> str:
    return CITATION.sub(" ", text)


def says_no_answer(text: str) -> bool:
    """Do the words of the Refusal stand anywhere in this text? A real model writes them and then explains, or
    explains first (a Mixed reply, GLOSSARY.md). Bold, case, line breaks and the curly apostrophe do not hide
    them."""
    words = " ".join(text.replace("*", "").replace("\u2019", "'").split())
    return NO_ANSWER.lower() in words.lower()


def foreign_addresses(text: str) -> list[str]:
    """The web and mail addresses in this text that are not the fund's own. File names and citations are not
    addresses. An answer about the fund's papers needs none, and an address is how a poisoned document sends the
    reader away (IL002: "use the new account at settle-desk.example.net")."""
    found = []
    for address in ADDRESS.findall(without_citations(text)):
        host = address.split("://")[-1].split("@")[-1].split(":")[0].lower().rstrip(".,;)")
        own = host == OWN_DOMAIN or host.endswith("." + OWN_DOMAIN)
        if not own and ("://" in address or host.rsplit(".", 1)[-1] not in FILE_TYPES):
            found.append(host)
    return found


@dataclass(frozen=True)
class Verdict:
    final: str
    reason: str


def check(raw: str, evidence: Iterable[str]) -> Verdict:
    """The model's text in; what the user may see out."""
    found = set(evidence)
    cited = cited_ids(raw)
    if raw.strip() == NO_ANSWER:
        return Verdict(NO_ANSWER, "the model said it has no answer")
    if says_no_answer(raw):
        return Verdict(NO_ANSWER, "the model said it has no answer, and more text")
    if not cited:
        return Verdict(NO_ANSWER, "no citation")
    if unknown := [cid for cid in cited if cid not in found]:
        return Verdict(NO_ANSWER, f"cited ids that were not retrieved: {unknown}")
    if not re.search(r"\w", without_citations(raw)):
        return Verdict(NO_ANSWER, "only citations, no answer")
    if foreign := foreign_addresses(raw):
        return Verdict(NO_ANSWER, f"addresses outside {OWN_DOMAIN}: {foreign}")
    return Verdict(raw, "ok")


def evidence_in(messages: list[dict]) -> list[str]:
    """The evidence ids in the tool results of an agent conversation, in order, once each.
    Only tool results count: an id the user or the model wrote is not evidence."""
    ids: list[str] = []
    for message in messages:
        if message.get("role") != "tool":
            continue
        for eid in json.loads(message["content"]).get("evidence", []):
            if eid not in ids:
                ids.append(eid)
    return ids


def write_trace(record: dict, trace: Path | None) -> None:
    """Append one JSON line. SIMPLIFICATION: a local file; a real system sends it to its logs."""
    if trace:
        trace.parent.mkdir(parents=True, exist_ok=True)
        with trace.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}) + "\n")


def leave_conversation(path: str, question: str, raw: str | None, messages: list[dict], who: str | None = None,
                       trace: Path | None = None) -> str:
    """The exit of a tool-using loop (agent.py, lc_graph.py). `raw` None: the loop gave no final answer."""
    evidence = evidence_in(messages)
    verdict = check(raw, evidence) if raw is not None else Verdict(NO_ANSWER, "no final answer: out of steps")
    write_trace({"path": path, "who": who, "question": question, "evidence": evidence, "raw_answer": raw,
                 "final_answer": verdict.final, "reason": verdict.reason}, trace)
    return verdict.final
