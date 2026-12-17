"""An answer without made-up content: checks in code before and after the model.

    1. Search with the user's pre-filter (access.py). The model never sees a chunk the user may not see.
    2. BEFORE the model: nothing found, or even the best keyword match is weak (SearchIndex.relevant)
       -> "I don't have an answer".
       The model is not called. A forbidden question takes the same path as an unknown one, because the
       forbidden chunks were never in the search. Same words, same path: the answer does not tell that a
       secret document exists (requirement N3).
    3. The prompt: every chunk with its id, and the rule "answer only from these chunks, cite chunk ids,
       otherwise say exactly: I don't have an answer".
    4. AFTER the model: the one exit gate (gate.py). Every cited id must be one of the retrieved ids, and
       there must be at least one citation. Otherwise the answer is replaced by "I don't have an answer".
       The model is not trusted. The agent loop passes the same gate (decision 0012).
    5. One trace line per request (requirement O4): who, question, retrieved ids, prompt tokens, raw answer,
       final answer, and why. Prompt tokens are counted with the embedding model's tokenizer
       (SIMPLIFICATION: a real LLM has its own tokenizer, so its count differs a little).

What the checks CANNOT catch: a real citation on a chunk that does not hold the answer. That needs the model
to follow the rule, or a second check of the answer against the chunk (groundedness). The fakes here cannot
read, so `honest` answers from the first chunk even when that chunk is off topic.

    uv run python -m lab.rag.answer "How many days of paid time off do I get per year?" --user kim
    uv run python -m lab.rag.answer "..." --user leo --model bad-citation
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from .access import User, allowed_for, user
from .bm25 import terms
from .gate import NO_ANSWER, TRACE, check, cited_ids, write_trace  # noqa: F401 (cited_ids: used by callers)
from .search import MIN_KEYWORD_SCORE, SearchIndex

K = 5  # chunks that go into the prompt
RULE = (
    "Answer the question only from the chunks below.\n"
    "Cite the id of every chunk you use in square brackets, like [memo-d04#0000].\n"
    f"If the chunks do not hold the answer, say exactly: {NO_ANSWER}"
)


class Model(Protocol):
    def complete(self, prompt: str) -> str:
        """Prompt in, text out. A real LLM sits here; in this lab only fakes do."""


def build_prompt(question: str, index: SearchIndex, chunk_ids: list[str]) -> str:
    blocks = [f"[{cid}] {index.chunks[cid].title}\n{index.chunks[cid].text}" for cid in chunk_ids]
    return RULE + "\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


# ---------- the fakes ----------

def _chunks_in(prompt: str) -> list[tuple[str, str]]:
    """Read (chunk id, text) back out of a prompt made by build_prompt."""
    parts = re.split(r"^\[([^\[\]\s]+#\d{4})\] ", prompt.split("\n\nQuestion: ")[0], flags=re.MULTILINE)
    return list(zip(parts[1::2], parts[2::2]))


class HonestModel:
    """TEST FAKE: follows the rule. Takes the first chunk, picks its line with the most words of the
    question, and cites that chunk. It cannot tell whether the line really answers the question."""

    def complete(self, prompt: str) -> str:
        chunks = _chunks_in(prompt)
        if not chunks:
            return NO_ANSWER
        question = set(terms(prompt.rsplit("Question: ", 1)[-1]))
        chunk_id, text = chunks[0]
        best = max(text.splitlines(), key=lambda line: len(question & set(terms(line))))
        return f"{best.strip()} [{chunk_id}]"


class BadCitationModel:
    """TEST FAKE: answers, but cites a chunk that was not retrieved (a made-up source)."""

    def complete(self, prompt: str) -> str:
        return "The salary is USD 612,000 per year. [compensation-2026#0000]"


class NoCitationModel:
    """TEST FAKE: answers from its own memory, with no citation at all."""

    def complete(self, prompt: str) -> str:
        return "You get 30 days of paid time off per year."


MODELS: dict[str, Callable[[], Model]] = {
    "honest": HonestModel, "bad-citation": BadCitationModel, "no-citation": NoCitationModel,
}


# ---------- one request ----------

@dataclass
class Answer:
    who: str
    question: str
    retrieved: list[str]
    prompt_tokens: int
    raw_answer: str | None  # None: the model was not called
    final_answer: str
    reason: str


def answer(question: str, who: User, index: SearchIndex, model: Model, k: int = K,
           min_keyword_score: float | None = MIN_KEYWORD_SCORE,
           count_tokens: Callable[[str], int] = lambda text: len(text.split()),
           trace: Path | None = TRACE) -> Answer:
    retrieved = index.relevant(question, k, allowed_for(index, who), min_keyword_score)

    # BEFORE the model
    if not retrieved:
        result = Answer(who.id, question, retrieved, 0, None, NO_ANSWER, "nothing relevant found: model not called")
        return _traced(result, trace)

    prompt = build_prompt(question, index, retrieved)
    raw = model.complete(prompt)

    # AFTER the model: the one exit gate (gate.py), the same for every path
    verdict = check(raw, retrieved)
    return _traced(Answer(who.id, question, retrieved, count_tokens(prompt), raw, verdict.final, verdict.reason),
                   trace)


def _traced(result: Answer, trace: Path | None) -> Answer:
    write_trace({"path": "answer", **asdict(result)}, trace)
    return result


def main() -> None:
    from .embed import LocalModel
    from .ingest import open_index

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="leo")
    ap.add_argument("--model", choices=MODELS, default="honest")
    ap.add_argument("--k", type=int, default=K)
    ap.add_argument("--min-keyword-score", type=float, default=MIN_KEYWORD_SCORE)
    args = ap.parse_args()

    local = LocalModel()
    index = open_index(model=local)
    result = answer(args.question, user(args.user), index, MODELS[args.model](), args.k, args.min_keyword_score,
                    count_tokens=lambda text: len(local.spans(text)))
    print(f"retrieved:     {result.retrieved}")
    print(f"prompt tokens: {result.prompt_tokens}")
    print(f"model said:    {result.raw_answer}")
    print(f"check:         {result.reason}")
    print(f"answer:        {result.final_answer}")
    print(f"(trace line appended to {TRACE})")


if __name__ == "__main__":
    main()
