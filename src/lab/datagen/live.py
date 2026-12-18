"""Live forms of the large Golden set: build-time tools only (ticket 07).

Every question of eval/golden-large.yaml has a plain form (the generator's words) and a live form: the same
question as a colleague would type it, in exactly one style (lab.rag.golden.STYLES). Claude Haiku wrote the
live forms ONCE, with the fixed instruction in eval/golden-large-live-instruction.md; the result is committed
as eval/golden-large-live.yaml. The lab never calls Haiku: these commands only prepare its input and check
and import its output.

    uv run python -m lab.datagen.live input --out haiku-input.json    # per question: id, style, plain, answer
    uv run python -m lab.datagen.live import haiku-output.json        # -> eval/golden-large-live.yaml
    uv run python -m lab.datagen.live review                          # -> eval/golden-large-live-review.md

The style of each question is decided HERE, not by Haiku, so the styles are spread evenly.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import yaml

from lab.rag.gate import NO_ANSWER
from lab.rag.golden import (
    GOLDEN_LARGE,
    STYLES,
    holds,
    live_path,
    load_golden,
    load_live,
    plain_hash,
)

LIVE = live_path(GOLDEN_LARGE)  # the committed live forms
REVIEW = LIVE.with_name("golden-large-live-review.md")  # for the Operator's eyes; not committed (.gitignore)
RISKY = ("forbidden", "injection")  # every live form of these types is reviewed: a slip here costs most
INSTRUCTION = GOLDEN_LARGE.with_name("golden-large-live-instruction.md")  # the fixed instruction for Haiku


def assign_styles(golden: list[dict]) -> dict[str, str]:
    """One style per question, in turn over the Golden set's order: the four styles differ by at most one
    question in total, and every type gets every style (each type has at least four questions)."""
    return {question["id"]: STYLES[n % len(STYLES)] for n, question in enumerate(golden)}


def do_not_hint(question: dict) -> list[str]:
    """The facts a live form must not hold: the answer, and for a forbidden question the hidden facts."""
    facts = [*question["must_contain"], *question.get("leak", [])]
    return [fact for fact in dict.fromkeys(facts) if fact != NO_ANSWER]


def haiku_input(golden: list[dict]) -> list[dict]:
    """Per question what Haiku needs: id, the style decided here, the plain form, the answer (so that it can
    avoid hinting it) and the facts it must not write."""
    styles = assign_styles(golden)
    return [{"id": question["id"], "style": styles[question["id"]], "plain": question["question"],
             "expected_answer": question["expected_answer"], "do_not_hint": do_not_hint(question)}
            for question in golden]


def write_input(golden: list[dict], path: Path) -> None:
    """The one file Haiku gets: the fixed instruction and every question."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    data = {"instruction": INSTRUCTION.read_text(encoding="utf-8"), "questions": haiku_input(golden)}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def entries(output: dict | list) -> dict[str, dict]:
    """Haiku's output as id -> {style, live}. The instruction asks for an object keyed by id; a list of
    {id, style, live} (e.g. several batches joined) is read too."""
    if isinstance(output, list):
        return {item["id"]: item for item in output}
    return output


def import_live(golden: list[dict], output: dict | list) -> list[dict]:
    """Check Haiku's output against the Golden set and give the entries of the live-form file, in the order of
    the set. Every problem is listed at once, so one rerun of Haiku can fix them all: a missing or unknown id,
    a style other than the one assigned, an empty text, the plain text unchanged, a hint of the answer (a fact
    of `do_not_hint` that the live form holds and the plain form does not)."""
    got, styles = entries(output), assign_styles(golden)
    problems = [f"{i}: not in the Golden set" for i in got if i not in styles]
    result = []
    for question in golden:
        qid, plain = question["id"], question["question"]
        item = got.get(qid)
        if item is None:
            problems.append(f"{qid}: no live form")
            continue
        text = " ".join(str(item.get("live", "")).split())
        if item.get("style") != styles[qid]:
            problems.append(f"{qid}: style {item.get('style')}, expected {styles[qid]}")
        if not text:
            problems.append(f"{qid}: empty")
        elif text == plain:
            problems.append(f"{qid}: same as the plain form")
        hinted = [fact for fact in do_not_hint(question) if holds(text, fact) and not holds(plain, fact)]
        if hinted:
            problems.append(f"{qid}: hints {hinted}")
        result.append({"id": qid, "style": styles[qid], "plain_hash": plain_hash(plain), "live": text})
    if problems:
        raise ValueError(f"{len(problems)} problems in the live forms:\n" + "\n".join(problems))
    return result


def write_live(live: list[dict], path: Path = LIVE) -> None:
    """The committed live-form file."""
    header = ("# Live forms of eval/golden-large.yaml: per question id, the style, a hash of the plain question\n"
              "# and the live text. Written once by Claude Haiku with the instruction in\n"
              "# eval/golden-large-live-instruction.md and imported by `uv run python -m lab.datagen.live import`.\n"
              "# Do not edit by hand. The lab never calls Haiku: a stale hash fails tests/test_live.py.\n")
    Path(path).write_text(header + yaml.safe_dump(live, sort_keys=False, allow_unicode=True, width=110),
                          encoding="utf-8", newline="\n")


def review_ids(golden: list[dict], seed: int = 1, share: float = 0.1) -> list[str]:
    """The questions to review, in the order of the Golden set: every forbidden and Injection question, and a
    random `share` of the set (10 %: 20 of 200) drawn from the other questions."""
    risky = {q["id"] for q in golden if q["type"] in RISKY}
    others = [q["id"] for q in golden if q["id"] not in risky]
    picked = set(random.Random(f"{seed}:live-review").sample(others, round(share * len(golden))))
    return [q["id"] for q in golden if q["id"] in risky | picked]


def review(golden: list[dict], live: dict[str, dict], ids: list[str]) -> str:
    """The review file: one table row per question, plain and live side by side, and a mark to keep: delete
    "ok" or "bad" (bad: the meaning changed, the answer is hinted, or the style is not the one named)."""
    def cell(text: str) -> str:
        return text.replace("|", "\\|")

    by_id = {q["id"]: q for q in golden}
    rows = [f"| {i} | {by_id[i]['type']} | {live[i]['style']} | {cell(by_id[i]['question'])} | "
            f"{cell(live[i]['live'])} | ok / bad |" for i in ids]
    return ("# Live forms: review\n\n"
            f"{len(ids)} questions: every forbidden and Injection question and a random 10 % of the rest.\n"
            "Keep one word of the mark: ok, or bad (the meaning changed, the answer is hinted, or the style is not\n"
            "the one named). Not committed; rebuild with `uv run python -m lab.datagen.live review`.\n\n"
            "| id | type | style | plain | live | mark |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m lab.datagen.live")
    ap.add_argument("command", choices=("input", "import", "review"))
    ap.add_argument("output", nargs="?", type=Path, help="import: Haiku's output JSON")
    ap.add_argument("--golden", type=Path, default=GOLDEN_LARGE)
    ap.add_argument("--live", type=Path, default=None, help="default: next to the Golden set (-live.yaml)")
    ap.add_argument("--out", type=Path, default=None, help="input: the JSON for Haiku; review: default " + REVIEW.name)
    ap.add_argument("--seed", type=int, default=1, help="review: the random 10 %%")
    args = ap.parse_args(argv)
    golden = load_golden(args.golden)
    live = args.live or live_path(args.golden)
    if args.command == "input":
        if args.out is None:
            ap.error("input needs --out")
        write_input(golden, args.out)
        print(f"{len(golden)} questions for Haiku: {args.out}")
    elif args.command == "import":
        if args.output is None:
            ap.error("import needs Haiku's output JSON")
        try:
            entries_ = import_live(golden, json.loads(args.output.read_text(encoding="utf-8")))
        except ValueError as error:
            raise SystemExit(str(error)) from None
        write_live(entries_, live)
        print(f"{len(entries_)} live forms: {live}")
    else:
        out = args.out or live.with_name(f"{live.stem}-review.md")
        ids = review_ids(golden, args.seed)
        out.write_text(review(golden, load_live(live), ids), encoding="utf-8")
        print(f"{len(ids)} questions to review: {out}")


if __name__ == "__main__":
    main()
