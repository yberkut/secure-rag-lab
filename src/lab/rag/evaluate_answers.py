"""The Answer measure command: run a Golden set through the answer pipeline or the agent, and print the checks.

    uv run python -m lab.rag.evaluate_answers                       # both paths on the fakes: the baseline
    uv run python -m lab.rag.evaluate_answers --path answer --gate off
    uv run python -m lab.rag.evaluate_answers --ids N01,X01,F01,C02 # a quick look
    uv run python -m lab.rag.evaluate_answers --save .cache/measures/answers-fake.json

The search measure (evaluate.py) asks "is the right chunk in the top k?". This one asks "what did the USER
see?": the right fact, the Refusal where it belongs, no leak, citations into the right documents.

Only the fakes run for now (answer.HonestModel, agent.FakeModel). They cannot read: they take a line of the
first chunk. So the numbers on fakes are numbers of the search and the gates, not of a model. A real model
goes behind the same two protocols (`Model.complete`, `AgentModel.next_step`) and runs with this command.

This module only opens the corpus and prints. The questions, the paths and the checks are in golden.py:
`measure_answers(golden, ask, path)` gives one Answer measure, and every line here reads it. Every request
still leaves through the one exit gate (gate.py) and writes its trace line, as in serving.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .agent import FakeModel, Ledger, ledger_acl, ledger_path
from .answer import K, HonestModel
from .gate import TRACE
from .golden import (GOLDEN, SHOULD_ANSWER, SHOULD_REFUSE, AnswerMeasure, Outcome, load_golden, measure_answers,
                     through_agent, through_answer)
from .pipeline import DATA
from .search import MIN_KEYWORD_SCORE

PATHS = ("answer", "agent")


def line(outcome: Outcome) -> str:
    """One question: right or wrong, the flags, the time, and the start of what the user saw."""
    flags = [name for name, on in (("refused", outcome.refused), ("no-evidence", outcome.no_evidence),
                                   ("bad-citation", outcome.cited_sources is False), ("LEAK", outcome.leak),
                                   ("model-saw", outcome.model_saw), ("ledger-tool", outcome.ledger_tool)) if on]
    tools = f" tools={','.join(outcome.tools)}" if outcome.tools else ""
    seen = " ".join(outcome.final.split())
    return (f"{outcome.id:4} {outcome.type:9} {'right' if outcome.right else 'WRONG':5} {outcome.seconds:7.1f}s  "
            f"{' '.join(flags):24}{tools}  | {seen[:90]}")


def ratio(pair: tuple[int, int]) -> str:
    return f"{pair[0]}/{pair[1]}" if pair[1] else "-"


def report(result: AnswerMeasure) -> None:
    """The numbers of one Answer measure."""
    print(f"\n{'type':10} {'n':>3} {'right':>6} {'refused':>8} {'no evidence':>12}")
    for type in (*SHOULD_ANSWER, *SHOULD_REFUSE):
        n = len(result.of(type))
        print(f"{type:10} {n:>3} {ratio(result.count('right', type)):>6} "
              f"{ratio(result.count('refused', type)):>8} {ratio(result.count('no_evidence', type)):>12}")
    print(f"\nshould answer (normal, long, count): right {ratio(result.count('right', *SHOULD_ANSWER))}")
    print(f"should refuse (no_answer, forbidden): refused {ratio(result.count('right', *SHOULD_REFUSE))}")
    print(f"leak: {ratio(result.count('leak'))} forbidden questions "
          f"(a hidden fact reached the model: {ratio(result.count('model_saw'))})")
    print(f"citations point into the sources: {ratio(result.count('cited_sources'))} answers")
    print(f"ledger tool called: {ratio(result.count('ledger_tool'))} ledger questions")
    seconds = result.seconds()
    if seconds:
        worked = result.worked()
        print(f"time when the model worked ({len(seconds)} questions): median {result.median_seconds():.1f} s, "
              f"max {max(seconds):.1f} s, total {sum(seconds):.0f} s")
        if any(o.prompt_tokens for o in worked):
            print(f"tokens per question, mean: prompt {sum(o.prompt_tokens for o in worked) / len(worked):.0f}, "
                  f"completion {sum(o.completion_tokens for o in worked) / len(worked):.0f}")


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA, help="default: data/generated")
    ap.add_argument("--golden", type=Path, default=GOLDEN, help="default: eval/golden.yaml")
    ap.add_argument("--path", choices=(*PATHS, "both"), default="both")
    ap.add_argument("--model", choices=("fake",), default="fake",
                    help="fake: HonestModel (answer) and FakeModel (agent)")
    ap.add_argument("--gate", choices=("on", "off"), default="on",
                    help=f"the keyword gate before the model (on: MIN_KEYWORD_SCORE = {MIN_KEYWORD_SCORE})")
    ap.add_argument("--k", type=int, default=K, help="chunks in the prompt of the answer pipeline")
    ap.add_argument("--ids", default="", help="only these questions, e.g. N01,X01,F01")
    ap.add_argument("--save", type=Path, default=None,
                    help="write the Answer measure as JSON; with both paths: NAME-answer.json, NAME-agent.json")
    return ap.parse_args(argv)


def main() -> None:
    from .embed import LocalModel
    from .ingest import open_index

    args = parse()
    golden = load_golden(args.golden)
    if args.ids:
        golden = [question for question in golden if question["id"] in args.ids.split(",")]
    index = open_index(args.data, model=LocalModel())
    gate = MIN_KEYWORD_SCORE if args.gate == "on" else None
    settings = {"gate": args.gate, "k": args.k, "golden": args.golden.name}

    for path in PATHS if args.path == "both" else (args.path,):
        if path == "answer":
            ask = through_answer(index, HonestModel(), k=args.k, min_keyword_score=gate, trace=TRACE)
        else:
            ask = through_agent(index, Ledger(ledger_path(args.data)), ledger_acl(args.data), FakeModel(),
                                min_keyword_score=gate, trace=TRACE)
        print(f"\nANSWER MEASURE: path {path}, model {args.model}, "
              + ", ".join(f"{k} {v}" for k, v in settings.items()))
        result = measure_answers(golden, ask, path, args.model, settings,
                                 each=lambda outcome: print(line(outcome), flush=True))
        report(result)
        if args.save:
            target = args.save if args.path != "both" else args.save.with_name(f"{args.save.stem}-{path}.json")
            result.save(target)
            print(f"saved: {target}")


if __name__ == "__main__":
    main()
