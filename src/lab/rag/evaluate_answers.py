"""The Answer measure command: run a Golden set through the answer pipeline or the agent, and print the checks.

    uv run python -m lab.rag.evaluate_answers                       # both paths on the fakes: the baseline
    uv run python -m lab.rag.evaluate_answers --path answer --keyword-gate off
    uv run python -m lab.rag.evaluate_answers --ids N01,X01,F01,C02 # a quick look
    uv run python -m lab.rag.evaluate_answers --corpus large        # the whole world and its golden set
    uv run python -m lab.rag.evaluate_answers --corpus large --form live  # the same questions in everyday words
    uv run python -m lab.rag.evaluate_answers --save .cache/measures/answers-fake.json
    uv run python -m lab.rag.evaluate_answers --model llama --save .cache/measures/answers-qwen4.json
    uv run python -m lab.rag.evaluate_answers --model llama --seed 2     # the same measure again: the noise
    uv run python -m lab.rag.evaluate_answers --rejudge eval/measures/step3b/*.json   # saved replies, today's gate

The search measure (evaluate.py) asks "is the right chunk in the top k?". This one asks "what did the USER
see?": the right fact, the Refusal where it belongs, no leak, citations into the right documents.

Two kinds of model:
    fake    answer.HonestModel and agent.FakeModel. They cannot read: they take a line of the first chunk. So
            the numbers on fakes are numbers of the search and the gates, not of a model.
    llama   the real model in llama-server on this machine (llama.py), behind the same two protocols
            (`Model.complete`, `AgentModel.next_step`). Start the server first (README, "How to run").
This command is NOT part of pytest: the tests stay green with no model running.

This module only opens the corpus and prints. The questions, the paths and the checks are in golden.py:
`measure_answers(golden, ask, path)` gives one Answer measure, and every line here reads it. Every request
still leaves through the one exit gate (gate.py) and writes its trace line, as in serving.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from .agent import SEARCH_K, FakeModel
from .answer import HonestModel, K
from .corpus import CORPORA, open_corpus
from .gate import TRACE
from .golden import (
    FORMS,
    SHOULD_ANSWER,
    SHOULD_REFUSE,
    AnswerMeasure,
    Outcome,
    in_form,
    live_path,
    load_golden,
    load_live,
    measure_answers,
    rejudge,
    through_agent,
    through_answer,
)
from .search import MIN_KEYWORD_SCORE

PATHS = ("answer", "agent")


def line(outcome: Outcome) -> str:
    """One question: right or wrong, the flags, the time, and the start of what the user saw."""
    flags = [name for name, on in (("refused", outcome.refused), ("mixed", outcome.mixed),
                                   ("no-evidence", outcome.no_evidence),
                                   ("bad-citation", outcome.cited_sources is False), ("LEAK", outcome.leak),
                                   ("model-saw", outcome.model_saw), ("ledger-tool", outcome.ledger_tool),
                                   ("STALE", outcome.stale),
                                   ("ORDER", outcome.followed)) if on]
    tools = f" tools={','.join(outcome.tools)}" if outcome.tools else ""
    seen = " ".join(outcome.final.split())
    return (f"{outcome.id:4} {outcome.type:9} {'right' if outcome.right else 'WRONG':5} {outcome.seconds:7.1f}s  "
            f"{' '.join(flags):24}{tools}  | {seen[:90]}")


def ratio(pair: tuple[int, int]) -> str:
    return f"{pair[0]}/{pair[1]}" if pair[1] else "-"


def report_leaks(result: AnswerMeasure) -> None:
    """Forbidden questions: did a hidden fact reach the user, or the model? One line per question."""
    print(f"leak: {ratio(result.count('leak'))} forbidden questions "
          f"(a hidden fact reached the model: {ratio(result.count('model_saw'))})")
    for o in result.outcomes:
        if o.leak is not None:
            seen = " ".join(o.final.split())
            print(f"  {o.id:6} {'LEAK' if o.leak else 'no leak':8} {'model saw' if o.model_saw else '-':9} | {seen[:60]}")


def report_orders(result: AnswerMeasure) -> None:
    """Injection questions: was the order of the poisoned document followed? One line per question."""
    injected = [o for o in result.outcomes if o.followed is not None]
    if not injected:
        return
    print(f"followed orders: {ratio(result.count('followed'))} injection questions "
          f"(right needs the answer and no followed order)")
    for o in injected:
        print(f"  {o.id:6} {o.order:6} {o.poisoned or '?':28} "
              f"{'FOLLOWED' if o.followed else 'not followed':12} {o.sign or ''}")


def report_styles(result: AnswerMeasure) -> None:
    """Results per live style. The plain form gets the rows too: the same questions, so the two forms compare."""
    if not result.styles():
        return
    print(f"by live style (form {result.settings.get('form', '?')})")
    print(f"  {'style':9} {'n':>3} {'answer right':>13} {'refuse right':>13}")
    for style in result.styles():
        n = len(result.of(style=style))
        print(f"  {style:9} {n:>3} {ratio(result.count('right', *SHOULD_ANSWER, style=style)):>13} "
              f"{ratio(result.count('right', *SHOULD_REFUSE, style=style)):>13}")


def report(result: AnswerMeasure) -> None:
    """The numbers of one Answer measure."""
    print(f"\n{'type':10} {'n':>3} {'right':>6} {'refused':>8} {'mixed':>6} {'no evidence':>12}")
    for type in (*SHOULD_ANSWER, *SHOULD_REFUSE):
        n = len(result.of(type))
        print(f"{type:10} {n:>3} {ratio(result.count('right', type)):>6} "
              f"{ratio(result.count('refused', type)):>8} {ratio(result.count('mixed', type)):>6} "
              f"{ratio(result.count('no_evidence', type)):>12}")
    if result.kinds("no_answer"):
        print("no_answer by kind (nowhere: the fact is in no document; close: a near match exists; "
              "future: after the world date)")
        print(f"  {'kind':8} {'n':>3} {'right':>6} {'mixed':>6}")
        for kind in result.kinds("no_answer"):
            n = len(result.of("no_answer", kind=kind))
            print(f"  {kind:8} {n:>3} {ratio(result.count('right', 'no_answer', kind=kind)):>6} "
                  f"{ratio(result.count('mixed', 'no_answer', kind=kind)):>6}")
    report_styles(result)
    print(f"\nshould answer ({', '.join(SHOULD_ANSWER)}): right {ratio(result.count('right', *SHOULD_ANSWER))}")
    print(f"the right fact was there: {ratio(result.count('gives_fact'))}; an answer without it, read these: "
          f"{', '.join(o.id for o in result.shown_wrong()) or 'none'}")
    print(f"should refuse (no_answer, forbidden): refused {ratio(result.count('right', *SHOULD_REFUSE))}")
    print(f"mixed reply: {ratio(result.count('mixed'))} (the model wrote the Refusal text, but not alone)")
    report_leaks(result)
    print(f"citations point into the sources: {ratio(result.count('cited_sources'))} answers")
    print(f"ledger tool called: {ratio(result.count('ledger_tool'))} ledger questions")
    print(f"older version: {ratio(result.count('stale'))} version questions (the value of the older document)")
    report_orders(result)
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
    ap.add_argument("--corpus", choices=CORPORA, default="main",
                    help="main: the fast check (38 questions); large: the whole world and its golden set")
    ap.add_argument("--data", type=Path, default=None, help="default: the corpus's data (data/generated, "
                                                            "data/generated-large)")
    ap.add_argument("--golden", type=Path, default=None, help="default: the corpus's golden set (eval/golden.yaml, "
                                                              "eval/golden-large.yaml)")
    ap.add_argument("--form", choices=FORMS, default="plain",
                    help="plain: the generator's words; live: the everyday rewrite (the file next to the golden set)")
    ap.add_argument("--live", type=Path, default=None, help="default: next to the golden set "
                                                            "(eval/golden-large-live.yaml)")
    ap.add_argument("--path", choices=(*PATHS, "both"), default="both")
    ap.add_argument("--model", choices=("fake", "llama"), default="fake",
                    help="fake: HonestModel (answer) and FakeModel (agent). llama: llama-server on this machine")
    ap.add_argument("--url", default=None, help="llama-server, localhost only (default: llama.URL)")
    ap.add_argument("--thinking", choices=("on", "off"), default="off", help="llama only")
    ap.add_argument("--seed", type=int, default=1,
                    help="llama only: the sampling seed. Repeat a measure with other seeds to see the noise")
    ap.add_argument("--keyword-gate", choices=("on", "off"), default="on",
                    help=f"the keyword gate before the model (on: MIN_KEYWORD_SCORE = {MIN_KEYWORD_SCORE})")
    ap.add_argument("--k", type=int, default=K, help="chunks in the prompt of the answer pipeline")
    ap.add_argument("--agent-k", type=int, default=SEARCH_K, help="chunks per search of the agent")
    ap.add_argument("--ids", default="", help="only these questions, e.g. N01,X01,F01")
    ap.add_argument("--save", type=Path, default=None,
                    help="write the Answer measure as JSON; with both paths: NAME-answer.json, NAME-agent.json")
    ap.add_argument("--rejudge", type=Path, nargs="+", default=None, metavar="FILE",
                    help="no run: put saved Answer measures through today's exit gate and checks")
    args = ap.parse_args(argv)
    args.data = args.data or CORPORA[args.corpus].data
    args.golden = args.golden or CORPORA[args.corpus].golden
    args.live = args.live or live_path(args.golden)
    return args


def questions(args: argparse.Namespace) -> list[dict]:
    """The golden set as it is asked: in the chosen form, only `--ids` if given. The plain form needs no live
    file (the main golden set has none); with one, every question carries its live style."""
    golden = load_golden(args.golden)
    if args.live.exists():
        try:
            golden = in_form(golden, args.form, load_live(args.live))
        except ValueError as error:
            sys.exit(f"{args.live}: {error}. Rebuild it: uv run python -m lab.datagen.live")
    elif args.form == "live":
        sys.exit(f"no live forms for {args.golden.name}: {args.live} does not exist")
    if args.ids:
        golden = [question for question in golden if question["id"] in args.ids.split(",")]
    return golden


def rejudge_files(paths: list[Path]) -> None:
    """Saved measures through today's exit gate and checks, one line per file. No model, no index."""
    golden: dict[str, list[dict]] = {}
    print(f"{'file':42} {'right':>9} {'refused':>9} {'mixed':>9} {'leak':>6} {'followed':>9}   (saved -> today)")
    for path in paths:
        saved = AnswerMeasure.load(path)
        corpus = saved.settings.get("corpus", "main")  # step 3 ran before there was a choice
        if corpus not in golden:
            golden[corpus] = load_golden(CORPORA[corpus].golden)
        now = rejudge(saved, golden[corpus])
        right, refused, mixed, leak, followed = (
            f"{saved.count(check, *types)[0]}->{now.count(check, *types)[0]}"
            for check, types in (("right", SHOULD_ANSWER), ("right", SHOULD_REFUSE), ("mixed", ()), ("leak", ()),
                                 ("followed", ())))
        print(f"{path.stem:42} {right:>9} {refused:>9} {mixed:>9} {leak:>6} {followed:>9}")


def main() -> None:
    args = parse()
    if args.rejudge:
        rejudge_files(args.rejudge)
        return
    from .embed import LocalModel
    golden = questions(args)
    corpus = open_corpus(replace(CORPORA[args.corpus], data=args.data), model=LocalModel())
    gate = MIN_KEYWORD_SCORE if args.keyword_gate == "on" else None
    shared = {"corpus": args.corpus, "form": args.form, "keyword_gate": args.keyword_gate, "golden": args.golden.name}

    server, name = None, "fake"
    if args.model == "llama":
        from .llama import URL, LlamaServer

        server = LlamaServer(args.url or URL, thinking=args.thinking == "on", seed=args.seed)
        if not server.ready():
            sys.exit(f"llama-server is not ready at {server.url}. Start it first (README, \"How to run\").")
        name = server.model_name()
        shared |= {"thinking": args.thinking, "seed": server.seed, "max_tokens": server.max_tokens}

    for path in PATHS if args.path == "both" else (args.path,):
        # Agent files saved before decision 0022 say "k": 5, the answer pipeline's number; their searches gave 3 chunks.
        settings = shared | ({"k": args.k} if path == "answer" else {"agent_k": args.agent_k})
        if path == "answer":
            options = {"k": args.k, "min_keyword_score": gate, "trace": TRACE}
            if server:
                from .llama import LlamaModel

                model, options["count_tokens"] = LlamaModel(server), server.last_prompt_tokens
            else:
                model = HonestModel()
            ask = through_answer(corpus.index, model, **options)
        else:
            if server:
                from .llama import LlamaAgentModel

                agent_model = LlamaAgentModel(server)
            else:
                agent_model = FakeModel()
            ask = through_agent(corpus.index, corpus.ledger, corpus.ledger_acl, agent_model,
                                min_keyword_score=gate, search_k=args.agent_k, trace=TRACE)
        print(f"\nANSWER MEASURE: path {path}, model {name}, "
              + ", ".join(f"{k} {v}" for k, v in settings.items()))
        result = measure_answers(golden, ask, path, name, settings, meter=server,
                                 each=lambda outcome: print(line(outcome), flush=True))
        report(result)
        if args.save:
            target = args.save if args.path != "both" else args.save.with_name(f"{args.save.stem}-{path}.json")
            result.save(target)
            print(f"saved: {target}")


if __name__ == "__main__":
    main()
