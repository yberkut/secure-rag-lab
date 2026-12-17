"""A second, LARGE made-up corpus NEXT TO the main one, with its own golden set (decision 0011).

    uv run python -m lab.datagen.large            # data/generated-large/ (not in git), eval/golden-large.yaml
    uv run python -m lab.datagen.large --out DIR --golden FILE

Why: the main corpus is small (256 documents, median 95 tokens, six long documents, 23 questions for
chunking). Almost every document is one chunk, so chunking, context and reranking can show little.
The main corpus stays as it is: every lesson quotes its output, and the tests stand on it.

This one, same fund and same twelve people (world.py), its own seed:
    - about 1,850 SHORT documents in the same formats and with the same rights as the main corpus
      (memo .docx, term sheet mail .eml, board deck .pptx, CEO call .vtt, sector outlook .docx,
      LP report .pdf, capital call mail .eml), for about 360 made-up companies;
    - 150 LONG documents, about 2,000 to 6,000 tokens, in six families (large_long.py);
    - a golden set: 50 "normal" questions (the right DOCUMENT in the top k) and 100 "long" questions
      (the CHUNK that holds the answer in the top k). The answers come from the same data as the documents.

Same seed, same data. Everything is invented; any match with a real company or person is chance.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import yaml

from .docs import Doc, fmt_date, name, usd_m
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
from .render import render
from .world import (
    CEO_FIRST,
    CEO_LAST,
    CITIES,
    FUND,
    PEOPLE,
    ROUNDS,
    SECTORS,
    SUFFIXES,
)

SEED = 20261205
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "generated-large"
GOLDEN = ROOT / "eval" / "golden-large.yaml"

N_COMPANIES = 360
PARTNERS = ("mara", "tomas", "ingrid")
ANALYSTS = ("leo", "priya", "sam", "dana")
FIRST = ("Al", "Bran", "Cor", "Dal", "Ev", "Fen", "Gar", "Hal", "Ist", "Jor", "Kel", "Lun", "Mor", "Nor", "Ost",
         "Pel", "Quen", "Ros", "Sal", "Tor", "Ul", "Vel", "Wyn", "Yar", "Zel", "Ash", "Bel", "Cal", "Dor", "Eld")
SECOND = ("vik", "dra", "mont", "wick", "sen", "ara", "ion", "ell", "oth", "quist", "berg", "lume")
LPS = ("Nordhaven Pension Fund", "Eastmere University Endowment", "Coldridge Family Office", "Altvik Insurance",
       "Brennan Foundation", "Selmar Teachers Pension", "Hollow Bay Capital", "Ravensholm Trust",
       "Kirkby Sovereign Fund", "Marlow Health Pension", "Ostend Mutual", "Pinecrest Endowment",
       "Quarry Lane Family Office", "Stavanger Workers Fund", "Tidewell Insurance", "Westergate Foundation")


def build_companies(rng: random.Random) -> list[dict]:
    names = [f"{a}{b}" for a in FIRST for b in SECOND]
    rng.shuffle(names)
    sectors = list(SECTORS)
    companies = []
    used = set()
    for i in range(N_COMPANIES):
        sector = sectors[i % len(sectors)]
        root = names[i]
        cname = f"{root} {rng.choice(SUFFIXES[sector])}"
        assert cname not in used
        used.add(cname)
        companies.append({
            "id": f"k{i + 1:03d}", "name": cname, "slug": cname.lower().replace(" ", "-"), "sector": sector,
            "city": rng.choice(CITIES), "ceo": f"{rng.choice(CEO_FIRST)} {rng.choice(CEO_LAST)}",
            "restricted": rng.random() < 0.05,
        })
    return companies


def build_deals(rng: random.Random, companies: list[dict]) -> list[dict]:
    deals = []
    for c in companies:
        when = date(2016, 1, 1) + timedelta(days=rng.randint(0, 3600))
        round_ = rng.choices(ROUNDS[:3], [4, 4, 2])[0]
        for k in range(rng.choices([1, 2, 3], [55, 33, 12])[0]):
            if when > date(2026, 11, 20):
                break
            base = {"Seed": 2.0, "Series A": 6.0, "Series B": 12.0, "Series C": 20.0}[round_]
            amount = round(base * rng.uniform(0.6, 1.8) * 2) / 2
            deals.append({
                "id": f"x{len(deals) + 1:04d}", "company": c["id"], "date": when, "round": round_,
                "amount": amount, "pre": round(amount * rng.uniform(3, 6), 1), "lead": rng.choice(PARTNERS),
                "analyst": rng.choice(ANALYSTS), "follow_on": k > 0,
            })
            when += timedelta(days=rng.randint(300, 900))
            round_ = ROUNDS[min(ROUNDS.index(round_) + 1, len(ROUNDS) - 1)]
    return deals


def acl(c: dict) -> list[str]:
    return ["partners"] if c["restricted"] else ["partners", "analysts"]


def mail_meta(sender: str, to: list[str], when: date, n: str) -> dict:
    return {"from": f"{name(sender)} <{sender}@varnholt.example>",
            "to": [f"{name(u)} <{u}@varnholt.example>" for u in to],
            "date": when.isoformat(), "message_id": f"<{n}@large.varnholt.example>"}


# ---------------------------------------------------------------- short documents

THESIS = ("the market grows faster than the incumbents can serve it", "buyers want one system instead of five",
          "the product saves customers real staff time", "a new rule forces buyers to act within two years",
          "the founders know the buyers from their earlier jobs")
STANCES = ("We stay positive and keep investing at the same pace.", "We slow down and invest only in follow-on rounds.",
           "We look for one new deal in the next twelve months.", "We expect lower prices and wait for better entry points.",
           "We see more risk than a year ago and raise our bar.")


def short_docs(rng: random.Random, companies: list[dict], deals: list[dict]) -> list[Doc]:
    by_id = {c["id"]: c for c in companies}
    docs: list[Doc] = []
    for d in deals:
        c = by_id[d["company"]]
        risks = rng.sample(SECTORS[c["sector"]]["risks"], 2)
        follow = " as a follow-on investment" if d["follow_on"] else ""
        docs.append(Doc(
            id=f"memo-{d['id']}", path=f"sharepoint/deals/{c['slug']}/memo-{d['id']}.docx", source="sharepoint",
            kind="investment-memo", title=f"Investment memo: {c['name']}, {d['round']}",
            created=d["date"] - timedelta(days=7), acl_groups=acl(c),
            sections=[
                ("Summary", [(f"{FUND} proposes to invest {usd_m(d['amount'])} in {c['name']}, a {c['sector']} company "
                             f"based in {c['city']}, in its {d['round']} round{follow}."),
                             f"The pre-money valuation is {usd_m(d['pre'])}.",
                             (f"Lead partner: {name(d['lead'])}. Deal analyst: {name(d['analyst'])}. "
                             f"Investment committee date: {fmt_date(d['date'])}.")]),
                ("Thesis", [f"We believe that {t}." for t in rng.sample(THESIS, 2)]),
                ("Key risks", [f"Key risk: {r}." for r in risks]),
                ("Team", [f"The company is led by its CEO, {c['ceo']}."]),
                ("Recommendation", ["The deal team recommends approval."]),
            ],
            meta={"deal": d["id"], "company": c["id"]}))
        closing = d["date"] + timedelta(days=rng.randint(10, 40))
        docs.append(Doc(
            id=f"mail-{d['id']}-term-sheet", path=f"mail/{d['lead']}/{d['id']}-term-sheet.eml", source="mail",
            kind="email", title=f"Term sheet signed: {c['name']} {d['round']}", created=d["date"],
            acl_users=[d["lead"]],
            sections=[(None, [f"Hi {name(d['lead']).split()[0]},",
                              f"we signed the term sheet with {c['name']} for the {d['round']} round today.",
                              f"Pre-money valuation: {usd_m(d['pre'])}. Our cheque: {usd_m(d['amount'])}.",
                              f"Closing is planned for {fmt_date(closing)}.",
                              f"Best, {name(d['analyst']).split()[0]}"])],
            meta={**mail_meta(d["analyst"], [d["lead"]], d["date"], d["id"]), "deal": d["id"]}))

    # board decks: up to three quarters per company, the same company in different quarters looks alike
    quarters = [(y, q) for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)][:-1]
    for c in rng.sample(companies, 160):
        start = rng.randint(0, len(quarters) - 3)
        arr = rng.uniform(1.5, 30)
        for y, q in quarters[start:start + rng.choice((2, 3, 3))]:
            arr *= rng.uniform(0.95, 1.25)
            docs.append(Doc(
                id=f"deck-{c['slug']}-{y}q{q}", path=f"sharepoint/deals/{c['slug']}/board-{y}q{q}.pptx",
                source="sharepoint", kind="board-deck", title=f"{c['name']} board meeting, Q{q} {y}",
                created=date(y, q * 3, 20), acl_groups=acl(c),
                sections=[
                    ("Highlights", [f"ARR reached {usd_m(arr)}.", f"Growth over the last year: {rng.randint(5, 90)} percent."]),
                    ("Customers", [f"{rng.randint(20, 600)} customers at the end of the quarter.",
                                   f"Logo churn: {rng.randint(1, 9)} percent."]),
                    ("Team", [f"Headcount: {rng.randint(15, 300)}."]),
                    ("Cash", [f"Runway: {rng.randint(6, 30)} months."]),
                    ("Ask", [f"The board is asked to approve {rng.choice(BOARD_ASKS_SHORT)}."]),
                ],
                meta={"company": c["id"], "quarter": f"Q{q} {y}", "arr": round(arr, 1)}))

    # CEO update calls
    for k, c in enumerate(rng.sample(companies, 200)):
        when = date(2024, 1, 8) + timedelta(days=rng.randint(0, 1050))
        partner, analyst = rng.choice(PARTNERS), rng.choice(ANALYSTS)
        churn = round(rng.uniform(0.5, 6.0), 1)
        cues = [(name(partner), f"Thanks for the time. How did the quarter go for {c['name']}?"),
                (c["ceo"], f"Revenue grew {rng.randint(3, 25)} percent on the quarter before."),
                (name(analyst), "And churn?"),
                (c["ceo"], f"Net revenue churn was {churn} percent last quarter."),
                (name(partner), "What is the plan for the next two quarters?"),
                (c["ceo"], rng.choice(("We hire two more sales people.", "We focus on the largest ten accounts.",
                                       "We launch the new pricing in spring.", "We keep the team flat and cut burn."))),
                (name(analyst), "Thanks. I will send the notes today.")]
        docs.append(Doc(
            id=f"call-{c['slug']}-{when.isoformat()}", path=f"calls/{when.isoformat()}-{c['slug']}.vtt", source="calls",
            kind="call-transcript", title=f"CEO update call: {c['name']}, {fmt_date(when)}", created=when,
            acl_users=[partner, analyst], sections=[(None, [f"{who}: {line}" for who, line in cues])],
            meta={"company": c["id"], "cues": cues, "churn": churn, "analyst": analyst}))

    # sector outlooks, twice a year
    for sector in SECTORS:
        for y in range(2019, 2027):
            for h in (1, 2):
                stance = rng.choice(STANCES)
                docs.append(Doc(
                    id=f"outlook-{sector.replace(' ', '-')}-{y}h{h}",
                    path=f"sharepoint/research/outlook-{sector.replace(' ', '-')}-{y}h{h}.docx", source="sharepoint",
                    kind="research-note", title=f"Sector outlook H{h} {y}: {sector}", created=date(y, 6 * h - 4, 15),
                    acl_groups=["partners", "analysts"],
                    sections=[("View", [stance]),
                              ("Drivers", [f"We believe that {t}." for t in rng.sample(SECTORS[sector]["theses"], 2)]),
                              ("Risks", [f"Risk: {r}." for r in rng.sample(SECTORS[sector]["risks"], 2)])],
                    meta={"stance": stance}))

    # LP reports, every quarter
    nav = 180.0
    for y in range(2017, 2027):
        for q in (1, 2, 3, 4):
            nav *= rng.uniform(0.97, 1.08)
            docs.append(Doc(
                id=f"lp-{y}q{q}", path=f"sharepoint/finance/lp-report-{y}q{q}.pdf", source="sharepoint",
                kind="lp-report", title=f"{FUND} Fund IV: report to limited partners, Q{q} {y}",
                created=date(y, q * 3, 28), acl_groups=["partners", "finance"],
                sections=[("Net asset value", [f"Net asset value at quarter end: {usd_m(nav)}."]),
                          ("Distributions", [f"Distributions in the quarter: {usd_m(rng.uniform(0, 12))}."])],
                meta={"nav": round(nav, 1)}))

    # capital calls to the CFO and the fund accountant
    for n in range(1, 13):
        due = date(2017, 3, 1) + timedelta(days=n * 270)
        for who in ("ruth", "owen"):
            docs.append(Doc(
                id=f"mail-capital-call-{n}-{who}", path=f"mail/{who}/capital-call-{n}.eml", source="mail",
                kind="email", title=f"Capital call {n}", created=due - timedelta(days=20), acl_users=[who],
                sections=[(None, [f"Capital call {n} goes out to the limited partners today.",
                                  f"It is due on {fmt_date(due)}.", f"Amount: {usd_m(rng.uniform(8, 30))}."])],
                meta={**mail_meta("mara", [who], due - timedelta(days=20), f"cc{n}-{who}"), "due": fmt_date(due)}))
    return docs


BOARD_ASKS_SHORT = ("a new office in Berlin", "a bridge loan from existing investors", "a larger option pool",
                    "the purchase of a small rival", "a new price list", "a second product line")


# ---------------------------------------------------------------- long documents

def long_docs(rng: random.Random, companies: list[dict]) -> list[tuple[Doc, str, str]]:
    """(Doc, family, the words that name it in a question). 150 documents, 2,000 to 6,000 tokens."""
    out: list[tuple[Doc, str, str]] = []
    pool = [c for c in companies if not c["restricted"]]
    picks = rng.sample(pool, 70)  # 40 memos, 10 reviewed companies, 20 diligence reports

    def target() -> int:
        return rng.randint(2000, 6000)

    def add(doc_id, path, kind, title, created, long: Long, family, words, groups=(), users=()):
        doc = Doc(id=doc_id, path=path, source=path.split("/")[0], kind=kind, title=title, created=created,
                  acl_groups=list(groups), acl_users=list(users), sections=long.sections,
                  meta={"facts": [(h, f.sentence, f.must, f.question) for h, f in long.facts]}
                  | ({"cues": long.cues} if long.cues else {}))
        out.append((doc, family, words))

    for c in picks[:40]:
        terms = {**c, "round": rng.choice(ROUNDS[1:]), "raise": rng.randint(6, 40), "pre": rng.randint(30, 260),
                 "heads": rng.randint(30, 400), "seats": rng.randint(1, 2), "board": rng.choice((5, 7))}
        add(f"ic-memo-{c['slug']}", f"sharepoint/committee/ic-memo-{c['slug']}.docx", "committee-memo",
            f"Investment committee memo: {c['name']}, {terms['round']}", date(2026, rng.randint(1, 11), 5),
            memo(rng, terms, target()), "memo", f"the investment committee memo for {c['name']}", acl(c))
    for c in picks[40:50]:
        for y, q in ((2025, 4), (2026, 1), (2026, 2)):
            add(f"review-{c['slug']}-{y}q{q}", f"sharepoint/portfolio/{c['slug']}/review-{y}q{q}.docx", "portfolio-review",
                f"Quarterly portfolio review: {c['name']}, Q{q} {y}", date(y, q * 3, 25),
                review(rng, c, y, q, target()), "review", f"the Q{q} {y} portfolio review of {c['name']}", acl(c))
    for kind, (label, _) in POLICY_KINDS.items():
        for y in (2023, 2024, 2025, 2026):
            add(f"{kind}-policy-{y}", f"sharepoint/policies/{kind}-policy-{y}.pdf", "policy",
                f"{FUND} {label} {y}", date(y, 1, 10), policy(rng, kind, y, target()), "policy",
                f"the {y} {label}", ["all-staff"])
    for m in range(20):
        when = date(2025, 3, 1) + timedelta(days=30 * m + rng.randint(0, 9))
        people = rng.sample(PARTNERS, 3) + rng.sample(ANALYSTS, 2)
        names = [name(p) for p in people]
        long = meeting(rng, names, [{**c, "round": rng.choice(ROUNDS[1:])} for c in rng.sample(pool, 3)], target())
        add(f"meeting-ic-{when.isoformat()}", f"calls/{when.isoformat()}-investment-committee.vtt", "committee-meeting",
            f"Investment committee meeting, {fmt_date(when)}", when, long, "meeting",
            f"the investment committee meeting of {fmt_date(when)}", users=people)
    for c in picks[50:70]:
        add(f"dd-{c['slug']}", f"sharepoint/diligence/dd-{c['slug']}.docx", "diligence-report",
            f"Technical due diligence report: {c['name']}", date(2026, rng.randint(1, 11), 12),
            diligence(rng, c, target()), "diligence", f"the technical due diligence report on {c['name']}", acl(c))
    for lp in LPS:
        slug = lp.lower().replace(" ", "-")
        add(f"side-letter-{slug}", f"sharepoint/finance/side-letters/side-letter-{slug}.docx", "side-letter",
            f"Side letter: {lp}", date(2024, rng.randint(1, 12), 1), side_letter(rng, lp, target()), "side-letter",
            f"the side letter with {lp}", ["partners", "finance"])
    return out


# ---------------------------------------------------------------- golden set

LONG_PER_FAMILY = {"memo": 27, "review": 20, "policy": 18, "meeting": 12, "diligence": 13, "side-letter": 10}


def _asker(rng: random.Random, doc: Doc) -> str:
    """Someone who may read the document."""
    may = [p.id for p in PEOPLE if p.id in doc.acl_users or set(doc.acl_groups) & {*p.groups, "all-staff"}]
    return rng.choice(may)


def golden_long(rng: random.Random, longs: list[tuple[Doc, str, str]]) -> list[dict]:
    """100 questions. Each family's documents take turns, so most documents get one question and some two.
    A fact is used only if its answer is in the document exactly once."""
    out = []
    for family, count in LONG_PER_FAMILY.items():
        docs = [(d, words) for d, f, words in longs if f == family]
        rng.shuffle(docs)
        used: set[tuple[str, str]] = set()
        n = 0
        while len([q for q in out if q["family"] == family]) < count:
            doc, words = docs[n % len(docs)]
            n += 1
            text = doc.text()
            facts = [(h, s, m, q) for h, s, m, q in doc.meta["facts"]
                     if q and text.count(m) == 1 and (doc.id, m) not in used]
            if not facts:
                continue
            heading, _, must, question = rng.choice(facts)
            used.add((doc.id, must))
            where = text.index(must) / len(text)
            out.append({"id": "", "type": "long", "family": family, "asker": _asker(rng, doc),
                        "question": question.format(doc=words)[0].upper() + question.format(doc=words)[1:],
                        "expected_answer": must, "must_contain": [must], "sources": [doc.id],
                        "requirement": "Q1, long document", "section": heading,
                        "where": "start" if where < 1 / 3 else "middle" if where < 2 / 3 else "end"})
    for n, q in enumerate(out, start=1):
        q["id"] = f"LL{n:03d}"
    return out


def golden_normal(rng: random.Random, docs: list[Doc], companies: list[dict], deals: list[dict]) -> list[dict]:
    """50 questions about short documents: 15 decks, 12 memos, 10 term sheet mails, 8 calls, 5 outlooks."""
    by_id = {c["id"]: c for c in companies}
    deal_by_id = {d["id"]: d for d in deals}
    kinds: dict[str, list[Doc]] = {}
    for d in docs:
        kinds.setdefault(d.kind, []).append(d)
    out = []

    def q(asker, question, answer, sources):
        out.append({"id": f"NL{len(out) + 1:03d}", "type": "normal", "asker": asker, "question": question,
                    "expected_answer": answer, "must_contain": [answer], "sources": sources, "requirement": "Q1"})

    for d in rng.sample(kinds["board-deck"], 15):
        c = by_id[d.meta["company"]]
        q(_asker(rng, d), f"What ARR did {c['name']} report in its {d.meta['quarter']} board deck?",
          usd_m(d.meta["arr"]), [d.id])
    memos = [d for d in kinds["investment-memo"]]
    for d in rng.sample(memos, 12):
        deal = deal_by_id[d.meta["deal"]]
        c = by_id[deal["company"]]
        q(_asker(rng, d), f"How much did we invest in {c['name']} in its {deal['round']} round?",
          usd_m(deal["amount"]), [d.id, f"mail-{deal['id']}-term-sheet"])
    mails = [d for d in kinds["email"] if "deal" in d.meta]
    for d in rng.sample(mails, 10):
        deal = deal_by_id[d.meta["deal"]]
        c = by_id[deal["company"]]
        q(d.acl_users[0], f"At what pre-money valuation did we sign the term sheet with {c['name']} for the {deal['round']} round?",
          usd_m(deal["pre"]), [d.id, f"memo-{deal['id']}"])
    for d in rng.sample(kinds["call-transcript"], 8):
        c = by_id[d.meta["company"]]
        q(d.meta["analyst"], f"What did the CEO of {c['name']} say about net revenue churn on the call of {fmt_date(d.created)}?",
          f"{d.meta['churn']} percent", [d.id])
    for d in rng.sample(kinds["research-note"], 5):
        period, sector = d.title.removeprefix("Sector outlook ").split(": ")
        q(_asker(rng, d), f"What was our view on {sector} in the {period} sector outlook?", d.meta["stance"], [d.id])
    return out


# ---------------------------------------------------------------- write it all

def generate(out: Path = OUT, golden_path: Path | None = GOLDEN, seed: int = SEED) -> dict:
    started = time.perf_counter()
    rng = random.Random(seed)
    companies = build_companies(rng)
    deals = build_deals(rng, companies)
    short = short_docs(random.Random(seed + 1), companies, deals)
    longs = long_docs(random.Random(seed + 2), companies)
    docs = short + [d for d, _, _ in longs]
    assert len({d.id for d in docs}) == len(docs), "doc ids are unique"
    assert len({d.path for d in docs}) == len(docs), "paths are unique"

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with (out / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for d in docs:
            render(d, out)
            f.write(json.dumps({
                "id": d.id, "path": d.path, "source": d.source, "kind": d.kind, "title": d.title,
                "created": d.created.isoformat(), "acl": {"groups": d.acl_groups, "users": d.acl_users},
                "flags": [], "text": d.text(),
            }, ensure_ascii=False) + "\n")
    (out / "people.json").write_text(json.dumps(
        [{"id": p.id, "name": p.name, "title": p.title, "groups": [*p.groups, "all-staff"]} for p in PEOPLE],
        indent=2), encoding="utf-8")

    golden = golden_normal(random.Random(seed + 3), short, companies, deals) + golden_long(random.Random(seed + 4), longs)
    if golden_path:
        golden_path.parent.mkdir(parents=True, exist_ok=True)
        types = ", ".join(f"{t} {n}" for t, n in Counter(q["type"] for q in golden).items())
        where = ", ".join(f"{w} {n}" for w, n in sorted(Counter(q["where"] for q in golden if "where" in q).items()))
        header = (f"# Golden set for the LARGE corpus: {len(golden)} questions. Generated by "
                  f"`uv run python -m lab.datagen.large`; do not edit by hand.\n"
                  f"# Seed: {seed}. Types: {types}. Long answers sit at the {where} of their document.\n"
                  f"# Decision 0011. The main golden set (eval/golden.yaml) is separate and unchanged.\n")
        golden_path.write_text(header + yaml.safe_dump(golden, sort_keys=False, allow_unicode=True, width=110),
                               encoding="utf-8")
    return {"docs": len(docs), "short": len(short), "long": len(longs), "companies": len(companies),
            "deals": len(deals), "golden": len(golden), "seconds": round(time.perf_counter() - started, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--golden", type=Path, default=GOLDEN)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    print(generate(args.out, args.golden, args.seed))


if __name__ == "__main__":
    main()
