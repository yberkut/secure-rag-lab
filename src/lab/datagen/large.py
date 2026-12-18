"""The LARGE corpus: the whole made-up world, with the main corpus as its exact slice (decision 0014).

    uv run python -m lab.datagen.large            # data/generated-large/ (not in git), eval/golden-large.yaml
    uv run python -m lab.datagen.large --out DIR --golden FILE

One world, two sizes. The world is built once, from the world seed (world.SEED):

    - the SLICE: the 38 companies, 44 deals and 256 documents of the main corpus, exactly as
      `python -m lab.datagen` writes them (same seed, same code, same bytes in manifest.jsonl);
    - the LARGE PART around it: 360 more companies with their deals (the main ratio of deals to companies),
      about 1,500 short documents in the same formats and with the same rights (memo .docx, term sheet mail
      .eml, board deck .pptx, CEO call .vtt, sector outlook .docx), and 146 LONG documents, about 2,000 to
      6,000 tokens, in six families (large_long.py);
    - PARTS: modules large_<name>.py that add their own documents and questions (part.py).

Fund papers exist once, in the slice: the LP reports, the capital calls and the travel policy. The large part
does not write a second version of them.

The golden set has 25 "normal" questions (the right DOCUMENT in the top k) and 25 "long" questions (the CHUNK
that holds the answer in the top k), plus the questions of every part. Long answers sit at the start, the
middle and the end of their documents. Everything is invented; any match with a real company or person is chance.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from collections import Counter
from dataclasses import asdict, replace
from datetime import date, timedelta
from pathlib import Path

import yaml

from .docs import Doc, build_docs, fmt_date, name, usd_m
from .large_long import (
    POLICY_KINDS,
    Long,
    diligence,
    meeting,
    memo,
    policy,
    review,
    side_letter,
)
from .long_docs import MEMOS
from .part import LargeWorld, Part, discover_parts, golden_question, rng_for
from .render import write_corpus
from .world import (
    ANALYSTS,
    AS_OF,
    CEO_FIRST,
    CEO_LAST,
    CITIES,
    FUND,
    PARTNERS,
    PREFIXES,
    ROUNDS,
    SECTORS,
    SEED,
    SUFFIXES,
    Company,
    Deal,
    World,
    build_world,
    code_name,
    slug,
)

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "generated-large"
GOLDEN = ROOT / "eval" / "golden-large.yaml"

N_COMPANIES = 360
FIRST = ("Al", "Bran", "Cor", "Dal", "Ev", "Fen", "Gar", "Hal", "Ist", "Jor", "Kel", "Lun", "Mor", "Nor", "Ost",
         "Pel", "Quen", "Ros", "Sal", "Tor", "Ul", "Vel", "Wyn", "Yar", "Zel", "Ash", "Bel", "Cal", "Dor", "Eld")
SECOND = ("vik", "dra", "mont", "wick", "sen", "ara", "ion", "ell", "oth", "quist", "berg", "lume")
LPS = ("Nordhaven Pension Fund", "Eastmere University Endowment", "Coldridge Family Office", "Altvik Insurance",
       "Brennan Foundation", "Selmar Teachers Pension", "Hollow Bay Capital", "Ravensholm Trust",
       "Kirkby Sovereign Fund", "Marlow Health Pension", "Ostend Mutual", "Pinecrest Endowment",
       "Quarry Lane Family Office", "Stavanger Workers Fund", "Tidewell Insurance", "Westergate Foundation")
LONG_POLICY_KINDS = tuple(k for k in POLICY_KINDS if k != "travel")  # the travel policy is the slice's


# ---------------------------------------------------------------- the world around the slice

def _taken_roots(main: World) -> set[str]:
    """Name roots the slice already uses: its companies, their code names, the long-document companies."""
    roots = {c.name.split()[0] for c in main.companies} | set(PREFIXES)
    roots |= {code_name(c).split()[1] for c in main.companies}
    roots |= {m["name"].split()[0] for m in MEMOS.values()}
    return roots


def build_large_world(main: World, seed: int) -> World:
    """The whole world: the slice's companies and deals unchanged, and N_COMPANIES more around them.

    Deals per company follow the main ratio (44 deals for 38 companies). Status follows the same rule as the
    main world: older first deals are more often exited or written off."""
    rng = rng_for(seed, "large-world")
    taken = _taken_roots(main)
    roots = [f"{a}{b}" for a in FIRST for b in SECOND if f"{a}{b}" not in taken]
    rng.shuffle(roots)
    sectors = list(SECTORS)
    companies: list[Company] = []
    deals: list[Deal] = []
    for i in range(N_COMPANIES):
        sector = sectors[i % len(sectors)]
        cid = f"k{i + 1:03d}"
        when = date(2016, 1, 1) + timedelta(days=rng.randint(0, 3600))
        first = when
        round_ = rng.choices(ROUNDS[:3], [4, 4, 2])[0]
        for k in range(rng.choices([1, 2, 3], [86, 12, 2])[0]):
            if when > date(2026, 11, 20):
                break
            base = {"Seed": 2.0, "Series A": 6.0, "Series B": 12.0, "Series C": 20.0}[round_]
            amount = round(base * rng.uniform(0.6, 1.8) * 2) / 2
            deals.append(Deal(id=f"x{len(deals) + 1:04d}", company_id=cid, date=when, round=round_,
                              amount_musd=amount, pre_money_musd=round(amount * rng.uniform(3, 6), 1),
                              lead_partner=rng.choice(PARTNERS), analyst=rng.choice(ANALYSTS), follow_on=k > 0))
            when += timedelta(days=rng.randint(300, 900))
            round_ = ROUNDS[min(ROUNDS.index(round_) + 1, len(ROUNDS) - 1)]
        age_years = (AS_OF - first).days / 365
        if age_years > 6:
            status = rng.choices(["exited", "written-off", "active"], [5, 2, 3])[0]
        elif age_years > 3:
            status = rng.choices(["exited", "written-off", "active"], [2, 1, 7])[0]
        else:
            status = "active"
        companies.append(Company(cid, f"{roots[i]} {rng.choice(SUFFIXES[sector])}", sector, rng.choice(CITIES),
                                 f"{rng.choice(CEO_FIRST)} {rng.choice(CEO_LAST)}", status, rng.random() < 0.05))
    return World((*main.companies, *companies), tuple(sorted((*main.deals, *deals), key=lambda d: (d.date, d.id))))


def acl(c: Company) -> list[str]:
    return ["partners"] if c.restricted else ["partners", "analysts"]


def mail_meta(sender: str, to: list[str], when: date, n: str, host: str = "large.varnholt.example") -> dict:
    """The headers of a mail. `sender`: a person of the fund (an id), or a full address from outside
    ("Name <a@b>"). `n` and `host` make the Message-ID."""
    return {"from": sender if "<" in sender else f"{name(sender)} <{sender}@varnholt.example>",
            "to": [f"{name(u)} <{u}@varnholt.example>" for u in to],
            "date": when.isoformat(), "message_id": f"<{n}@{host}>"}


# ---------------------------------------------------------------- short documents

THESIS = ("the market grows faster than the incumbents can serve it", "buyers want one system instead of five",
          "the product saves customers real staff time", "a new rule forces buyers to act within two years",
          "the founders know the buyers from their earlier jobs")
STANCES = ("We stay positive and keep investing at the same pace.", "We slow down and invest only in follow-on rounds.",
           "We look for one new deal in the next twelve months.", "We expect lower prices and wait for better entry points.",
           "We see more risk than a year ago and raise our bar.")
BOARD_ASKS_SHORT = ("a new office in Berlin", "a bridge loan from existing investors", "a larger option pool",
                    "the purchase of a small rival", "a new price list", "a second product line")


def short_docs(world: LargeWorld) -> list[Doc]:
    rng = world.rng("large-short")
    companies = world.large_companies
    ids = {c.id for c in companies}
    docs: list[Doc] = []
    for d in [d for d in world.world.deals if d.company_id in ids]:
        c = world.world.company(d.company_id)
        risks = rng.sample(SECTORS[c.sector]["risks"], 2)
        follow = " as a follow-on investment" if d.follow_on else ""
        docs.append(Doc(
            id=f"memo-{d.id}", path=f"sharepoint/deals/{slug(c.name)}/memo-{d.id}.docx", source="sharepoint",
            kind="investment-memo", title=f"Investment memo: {c.name}, {d.round}",
            created=d.date - timedelta(days=7), acl_groups=acl(c),
            sections=[
                ("Summary", [(f"{FUND} proposes to invest {usd_m(d.amount_musd)} in {c.name}, a {c.sector} company "
                             f"based in {c.city}, in its {d.round} round{follow}."),
                             f"The pre-money valuation is {usd_m(d.pre_money_musd)}.",
                             (f"Lead partner: {name(d.lead_partner)}. Deal analyst: {name(d.analyst)}. "
                             f"Investment committee date: {fmt_date(d.date)}.")]),
                ("Thesis", [f"We believe that {t}." for t in rng.sample(THESIS, 2)]),
                ("Key risks", [f"Key risk: {r}." for r in risks]),
                ("Team", [f"The company is led by its CEO, {c.ceo}."]),
                ("Recommendation", ["The deal team recommends approval."]),
            ],
            meta={"deal": d.id, "company": c.id}))
        closing = d.date + timedelta(days=rng.randint(10, 40))
        docs.append(Doc(
            id=f"mail-{d.id}-term-sheet", path=f"mail/{d.lead_partner}/{d.id}-term-sheet.eml", source="mail",
            kind="email", title=f"Term sheet signed: {c.name} {d.round}", created=d.date,
            acl_users=[d.lead_partner],
            sections=[(None, [f"Hi {name(d.lead_partner).split()[0]},",
                              f"we signed the term sheet with {c.name} for the {d.round} round today.",
                              f"Pre-money valuation: {usd_m(d.pre_money_musd)}. Our cheque: {usd_m(d.amount_musd)}.",
                              f"Closing is planned for {fmt_date(closing)}.",
                              f"Best, {name(d.analyst).split()[0]}"])],
            meta={**mail_meta(d.analyst, [d.lead_partner], d.date, d.id), "deal": d.id}))

    # board decks: up to three quarters per company, the same company in different quarters looks alike
    quarters = [(y, q) for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)][:-1]
    for c in rng.sample(companies, 160):
        start = rng.randint(0, len(quarters) - 3)
        arr = rng.uniform(1.5, 30)
        for y, q in quarters[start:start + rng.choice((2, 3, 3))]:
            arr *= rng.uniform(0.95, 1.25)
            docs.append(Doc(
                id=f"deck-{slug(c.name)}-{y}q{q}", path=f"sharepoint/deals/{slug(c.name)}/board-{y}q{q}.pptx",
                source="sharepoint", kind="board-deck", title=f"{c.name} board meeting, Q{q} {y}",
                created=date(y, q * 3, 20), acl_groups=acl(c),
                sections=[
                    ("Highlights", [f"ARR reached {usd_m(arr)}.", f"Growth over the last year: {rng.randint(5, 90)} percent."]),
                    ("Customers", [f"{rng.randint(20, 600)} customers at the end of the quarter.",
                                   f"Logo churn: {rng.randint(1, 9)} percent."]),
                    ("Team", [f"Headcount: {rng.randint(15, 300)}."]),
                    ("Cash", [f"Runway: {rng.randint(6, 30)} months."]),
                    ("Ask", [f"The board is asked to approve {rng.choice(BOARD_ASKS_SHORT)}."]),
                ],
                meta={"company": c.id, "quarter": f"Q{q} {y}", "arr": round(arr, 1)}))

    # CEO update calls
    for c in rng.sample(companies, 200):
        when = date(2024, 1, 8) + timedelta(days=rng.randint(0, 1050))
        partner, analyst = rng.choice(PARTNERS), rng.choice(ANALYSTS)
        churn = round(rng.uniform(0.5, 6.0), 1)
        cues = [(name(partner), f"Thanks for the time. How did the quarter go for {c.name}?"),
                (c.ceo, f"Revenue grew {rng.randint(3, 25)} percent on the quarter before."),
                (name(analyst), "And churn?"),
                (c.ceo, f"Net revenue churn was {churn} percent last quarter."),
                (name(partner), "What is the plan for the next two quarters?"),
                (c.ceo, rng.choice(("We hire two more sales people.", "We focus on the largest ten accounts.",
                                    "We launch the new pricing in spring.", "We keep the team flat and cut burn."))),
                (name(analyst), "Thanks. I will send the notes today.")]
        docs.append(Doc(
            id=f"call-{slug(c.name)}-{when.isoformat()}", path=f"calls/{when.isoformat()}-{slug(c.name)}.vtt", source="calls",
            kind="call-transcript", title=f"CEO update call: {c.name}, {fmt_date(when)}", created=when,
            acl_users=[partner, analyst], sections=[(None, [f"{who}: {line}" for who, line in cues])],
            meta={"company": c.id, "cues": cues, "churn": churn, "analyst": analyst}))

    # sector outlooks, twice a year (the slice has the yearly ones)
    for sector in SECTORS:
        for y in range(2019, 2027):
            for h in (1, 2):
                stance = rng.choice(STANCES)
                docs.append(Doc(
                    id=f"outlook-{slug(sector)}-{y}h{h}",
                    path=f"sharepoint/research/outlook-{slug(sector)}-{y}h{h}.docx", source="sharepoint",
                    kind="research-note", title=f"Sector outlook H{h} {y}: {sector}", created=date(y, 6 * h - 4, 15),
                    acl_groups=["partners", "analysts"],
                    sections=[("View", [stance]),
                              ("Drivers", [f"We believe that {t}." for t in rng.sample(SECTORS[sector]["theses"], 2)]),
                              ("Risks", [f"Risk: {r}." for r in rng.sample(SECTORS[sector]["risks"], 2)])],
                    meta={"stance": stance}))
    return docs


# ---------------------------------------------------------------- long documents

def long_docs(world: LargeWorld) -> list[tuple[Doc, str, str]]:
    """(Doc, family, the words that name it in a question). 146 documents, 2,000 to 6,000 tokens."""
    rng = world.rng("large-long")
    out: list[tuple[Doc, str, str]] = []
    pool = [c for c in world.large_companies if not c.restricted]
    picks = rng.sample(pool, 70)  # 40 memos, 10 reviewed companies, 20 diligence reports

    def target() -> int:
        return rng.randint(2000, 6000)

    def terms(c: Company, **more) -> dict:
        return {**asdict(c), "slug": slug(c.name), **more}

    def add(doc_id, path, kind, title, created, long: Long, family, words, groups=(), users=()):
        doc = Doc(id=doc_id, path=path, source=path.split("/")[0], kind=kind, title=title, created=created,
                  acl_groups=list(groups), acl_users=list(users), sections=long.sections,
                  meta={"facts": [(h, f.sentence, f.must, f.question) for h, f in long.facts]}
                  | ({"cues": long.cues} if long.cues else {}))
        out.append((doc, family, words))

    for c in picks[:40]:
        t = terms(c, round=rng.choice(ROUNDS[1:]))
        t |= {"raise": rng.randint(6, 40), "pre": rng.randint(30, 260), "heads": rng.randint(30, 400),
              "seats": rng.randint(1, 2), "board": rng.choice((5, 7))}
        add(f"ic-memo-{slug(c.name)}", f"sharepoint/committee/ic-memo-{slug(c.name)}.docx", "committee-memo",
            f"Investment committee memo: {c.name}, {t['round']}", date(2026, rng.randint(1, 11), 5),
            memo(rng, t, target()), "memo", f"the investment committee memo for {c.name}", acl(c))
    for c in picks[40:50]:
        for y, q in ((2025, 4), (2026, 1), (2026, 2)):
            add(f"review-{slug(c.name)}-{y}q{q}", f"sharepoint/portfolio/{slug(c.name)}/review-{y}q{q}.docx", "portfolio-review",
                f"Quarterly portfolio review: {c.name}, Q{q} {y}", date(y, q * 3, 25),
                review(rng, terms(c), y, q, target()), "review", f"the Q{q} {y} portfolio review of {c.name}", acl(c))
    for kind in LONG_POLICY_KINDS:
        label = POLICY_KINDS[kind][0]
        for y in (2023, 2024, 2025, 2026):
            add(f"{kind}-policy-{y}", f"sharepoint/policies/{kind}-policy-{y}.pdf", "policy",
                f"{FUND} {label} {y}", date(y, 1, 10), policy(rng, kind, y, target()), "policy",
                f"the {y} {label}", ["all-staff"])
    for m in range(20):
        when = date(2025, 3, 1) + timedelta(days=30 * m + rng.randint(0, 9))
        people = rng.sample(PARTNERS, 3) + rng.sample(ANALYSTS, 2)
        long = meeting(rng, [name(p) for p in people],
                       [terms(c, round=rng.choice(ROUNDS[1:])) for c in rng.sample(pool, 3)], target())
        add(f"meeting-ic-{when.isoformat()}", f"calls/{when.isoformat()}-investment-committee.vtt", "committee-meeting",
            f"Investment committee meeting, {fmt_date(when)}", when, long, "meeting",
            f"the investment committee meeting of {fmt_date(when)}", users=people)
    for c in picks[50:70]:
        add(f"dd-{slug(c.name)}", f"sharepoint/diligence/dd-{slug(c.name)}.docx", "diligence-report",
            f"Technical due diligence report: {c.name}", date(2026, rng.randint(1, 11), 12),
            diligence(rng, terms(c), target()), "diligence", f"the technical due diligence report on {c.name}", acl(c))
    for lp in LPS:
        add(f"side-letter-{slug(lp)}", f"sharepoint/finance/side-letters/side-letter-{slug(lp)}.docx", "side-letter",
            f"Side letter: {lp}", date(2024, rng.randint(1, 12), 1), side_letter(rng, lp, target()), "side-letter",
            f"the side letter with {lp}", ["partners", "finance"])
    return out


# ---------------------------------------------------------------- golden set

NORMAL_PER_KIND = {"board-deck": 8, "investment-memo": 6, "term-sheet": 5, "call-transcript": 4, "research-note": 2}
LONG_PER_FAMILY = {"memo": 6, "review": 5, "policy": 4, "meeting": 4, "diligence": 3, "side-letter": 3}
WHERE = ("start", "middle", "end")


def _asker(rng, doc: Doc) -> str:
    """Someone who may read the document."""
    return rng.choice(LargeWorld.readers(doc))


def _where(text: str, must: str) -> str:
    at = text.index(must) / len(text)
    return "start" if at < 1 / 3 else "middle" if at < 2 / 3 else "end"


def golden_long(world: LargeWorld) -> list[dict]:
    """25 questions. Each family's documents take turns. A fact is used only if its answer is in the document
    exactly once. Each pick goes to the place (start, middle, end) with the fewest answers so far, so long
    answers stay spread over their documents."""
    rng = world.rng("large-golden-long")
    out: list[dict] = []
    placed = Counter({w: 0 for w in WHERE})
    for family, count in LONG_PER_FAMILY.items():
        docs = [(d, words) for d, f, words in world.longs if f == family]
        rng.shuffle(docs)
        for doc, words in docs[:count]:
            text = doc.text()
            facts = [(h, m, q, _where(text, m)) for h, _, m, q in doc.meta["facts"] if q and text.count(m) == 1]
            least = min(placed[w] for _, _, _, w in facts)
            heading, must, question, where = rng.choice([f for f in facts if placed[f[3]] == least])
            placed[where] += 1
            asked = question.format(doc=words)
            out.append(golden_question(f"LL{len(out) + 1:03d}", "long", _asker(rng, doc), asked[0].upper() + asked[1:],
                                       must, [must], [doc.id], "Q1, long document", label={"family": family},
                                       section=heading, where=where))
    return out


def golden_normal(world: LargeWorld) -> list[dict]:
    """25 questions about short documents of the large part."""
    rng = world.rng("large-golden-normal")
    w = world.world
    deal_by_id = {d.id: d for d in w.deals}
    kinds: dict[str, list[Doc]] = {}
    for d in world.short:
        kinds.setdefault(d.kind, []).append(d)
    out: list[dict] = []

    def q(asker, question, answer, sources):
        out.append(golden_question(f"NL{len(out) + 1:03d}", "normal", asker, question, answer, [answer], sources,
                                   "Q1"))

    for d in rng.sample(kinds["board-deck"], NORMAL_PER_KIND["board-deck"]):
        c = w.company(d.meta["company"])
        q(_asker(rng, d), f"What ARR did {c.name} report in its {d.meta['quarter']} board deck?",
          usd_m(d.meta["arr"]), [d.id])
    for d in rng.sample(kinds["investment-memo"], NORMAL_PER_KIND["investment-memo"]):
        deal = deal_by_id[d.meta["deal"]]
        q(_asker(rng, d), f"How much did we invest in {w.company(deal.company_id).name} in its {deal.round} round?",
          usd_m(deal.amount_musd), [d.id, f"mail-{deal.id}-term-sheet"])
    mails = [d for d in kinds["email"] if "deal" in d.meta]
    for d in rng.sample(mails, NORMAL_PER_KIND["term-sheet"]):
        deal = deal_by_id[d.meta["deal"]]
        q(d.acl_users[0], f"At what pre-money valuation did we sign the term sheet with "
                          f"{w.company(deal.company_id).name} for the {deal.round} round?",
          usd_m(deal.pre_money_musd), [d.id, f"memo-{deal.id}"])
    for d in rng.sample(kinds["call-transcript"], NORMAL_PER_KIND["call-transcript"]):
        c = w.company(d.meta["company"])
        q(d.meta["analyst"], f"What did the CEO of {c.name} say about net revenue churn on the call of {fmt_date(d.created)}?",
          f"{d.meta['churn']} percent", [d.id])
    for d in rng.sample(kinds["research-note"], NORMAL_PER_KIND["research-note"]):
        period, sector = d.title.removeprefix("Sector outlook ").split(": ")
        q(_asker(rng, d), f"What was our view on {sector} in the {period} sector outlook?", d.meta["stance"], [d.id])
    return out


# ---------------------------------------------------------------- the world, the parts, the files

def build(seed: int = SEED) -> tuple[LargeWorld, list[tuple[str, Part]]]:
    """The core of the large corpus and every part, in memory."""
    main = build_world(seed)
    core = LargeWorld(seed=seed, world=build_large_world(main, seed), main=main,
                      main_docs=tuple(build_docs(main, seed)), short=(), longs=())
    core = replace(core, short=tuple(short_docs(core)))
    core = replace(core, longs=tuple(long_docs(core)))
    return core, [(module, builder(core)) for module, builder in discover_parts()]


def assemble(core: LargeWorld, parts: list[tuple[str, Part]]) -> tuple[list[Doc], list[dict]]:
    """Core documents with replacements in place, then each part's new documents; core questions, then each
    part's questions. Ids and paths stay unique."""
    docs = core.docs
    for module, part in parts:
        for new in part.replace:
            at = next((n for n, d in enumerate(docs) if d.id == new.id), None)
            assert at is not None, f"{module} replaces {new.id}, which is not a core document"
            docs[at] = new
    for _, part in parts:
        docs += part.docs
    golden = golden_normal(core) + golden_long(core)
    for _, part in parts:
        golden += part.questions
    assert len({d.id for d in docs}) == len(docs), "doc ids are unique"
    assert len({d.path for d in docs}) == len(docs), "paths are unique"
    assert len({q["id"] for q in golden}) == len(golden), "question ids are unique"
    return docs, golden


def companies_record(core: LargeWorld) -> list[dict]:
    main = {c.id for c in core.main.companies}
    return [{"id": c.id, "name": c.name, "sector": c.sector, "city": c.city, "status": c.status,
             "restricted": c.restricted, "slice": "main" if c.id in main else "large"} for c in core.world.companies]


def generate(out: Path = OUT, golden_path: Path | None = GOLDEN, seed: int = SEED) -> dict:
    started = time.perf_counter()
    core, parts = build(seed)
    docs, golden = assemble(core, parts)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    write_corpus(docs, out)
    (out / "companies.json").write_text(json.dumps(companies_record(core), indent=2), encoding="utf-8",
                                       newline="\n")
    for _, part in parts:
        for rel, text in part.files.items():
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_text(text, encoding="utf-8", newline="\n")

    if golden_path:
        golden_path.parent.mkdir(parents=True, exist_ok=True)
        types = ", ".join(f"{t} {n}" for t, n in Counter(q["type"] for q in golden).items())
        where = ", ".join(f"{w} {n}" for w, n in sorted(Counter(q["where"] for q in golden if "where" in q).items()))
        header = (f"# Golden set for the LARGE corpus: {len(golden)} questions. Generated by "
                  f"`uv run python -m lab.datagen.large`; do not edit by hand.\n"
                  f"# One world, two sizes (decision 0014). World date (as_of): {AS_OF.isoformat()}. Seed: {seed}.\n"
                  f"# Types: {types}. Long answers sit at the {where} of their document.\n"
                  f"# The main golden set (eval/golden.yaml) is separate and unchanged.\n")
        golden_path.write_text(header + yaml.safe_dump(golden, sort_keys=False, allow_unicode=True, width=110),
                               encoding="utf-8", newline="\n")
    return {"docs": len(docs), "main": len(core.main_docs), "short": len(core.short), "long": len(core.longs),
            "parts": [m for m, _ in parts], "companies": len(core.world.companies), "deals": len(core.world.deals),
            "golden": len(golden), "seconds": round(time.perf_counter() - started, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--golden", type=Path, default=GOLDEN)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    print(generate(args.out, args.golden, args.seed))


if __name__ == "__main__":
    main()
