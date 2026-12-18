"""The world ledger and the count questions of the LARGE corpus (decision 0014, ticket 02).

The world has one deal ledger for all its companies. The main corpus sees only its own 44 deals (docs.py writes
them); the large corpus sees every deal. This part puts the world ledger in the place of the main one (same id,
same path, same form, same rights: partners and finance), so the agent's ledger tools read it unchanged, and
writes the deal truth file (deals.json) next to the manifest, in the form of the main corpus.

15 count questions (ids CL001..), computed over the whole ledger. Each one says in `count` which ledger tool
answers it and with what filters, so a test can recompute the answer from deals.json alone. Their words follow
the patterns of the main count questions (C01 to C05). The askers are the five people who may read the ledger.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from .__main__ import deals_json
from .docs import _ledger, fmt_date, name, usd_m
from .part import LargeWorld, Part
from .world import PEOPLE_BY_ID, World

SUM_YEARS = (2018, 2020, 2022, 2025)
DEALS_SINCE = (("healthtech", date(2021, 1, 1)), ("logistics", date(2019, 7, 1)), ("climate", date(2023, 1, 1)),
               ("cybersecurity", date(2018, 3, 1)), ("fintech", date(2022, 1, 1)))
PAST_YEAR = ((date(2026, 12, 1), 10), (date(2025, 6, 30), 8), (date(2023, 12, 31), 5))
STATUSES = {"written-off": "have been written off", "exited": "have we exited"}
READERS = tuple(p for p in PEOPLE_BY_ID if PEOPLE_BY_ID[p].groups[0] in ("partners", "finance"))


def count_questions(w: World, askers: list[str]) -> list[dict]:
    out: list[dict] = []

    def q(question: str, answer: str, must: list[str], count: dict) -> None:
        out.append({"id": f"CL{len(out) + 1:03d}", "type": "count", "asker": askers[len(out) % len(askers)],
                    "question": question, "expected_answer": answer, "must_contain": must,
                    "sources": ["deal-ledger"], "requirement": "Q4, F3", "count": count})

    for year in SUM_YEARS:
        total = usd_m(round(sum(d.amount_musd for d in w.deals if d.date.year == year), 1))
        q(f"How much did we invest in total in {year}?", total, [total],
          {"tool": "sum_deal_amounts", "year": year})
    for sector, since in DEALS_SINCE:
        n = sum(1 for d in w.deals if w.company(d.company_id).sector == sector and d.date >= since)
        q(f"How many {sector} deals have we done since {fmt_date(since)}, follow-on rounds included?",
          f"{n} deals", [str(n)], {"tool": "count_deals", "sector": sector, "since": since.isoformat()})
    for until, more_than in PAST_YEAR:
        put_in: Counter[str] = Counter()
        for d in w.deals:
            if until - timedelta(days=365) < d.date <= until:
                put_in[d.company_id] += d.amount_musd
        big = sorted(w.company(c).name for c, amount in put_in.items() if amount > more_than)
        q(f"How many companies did we invest in over the past year (to {fmt_date(until)}) where we put in more "
          f"than USD {more_than} million in total?", f"{len(big)}" + (f": {', '.join(big)}" if big else ""),
          [str(len(big))], {"tool": "companies", "until": until.isoformat(), "more_than_musd": more_than})
    for status, words in STATUSES.items():
        n = sum(1 for c in w.companies if c.status == status)
        q(f"How many portfolio companies {words}?", str(n), [str(n)],
          {"tool": "companies", "status": status})
    (top, n_top), (_, n_next) = Counter(d.lead_partner for d in w.deals).most_common(2)
    assert n_top > n_next, "one partner leads the most deals"
    q("Which partner led the most deals, and how many?", f"{name(top)}, {n_top} deals", [name(top), str(n_top)],
      {"tool": "deals_per_lead_partner"})
    return out


def build_part(world: LargeWorld) -> Part:
    rng = world.rng("ledger")
    askers = list(READERS)
    rng.shuffle(askers)
    return Part(replace=_ledger(world.world), files={"deals.json": deals_json(world.world)},
                questions=count_questions(world.world, askers))
