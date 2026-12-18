"""Build the golden set: 30 questions with expected answers, from the world and the docs.

15 normal, 5 with no answer in the documents, 5 forbidden for the asker's role, 5 that count,
and 8 "long" questions whose answer sits in the middle of a long document (long_docs.py).
The answers come from the same data as the documents, so they cannot drift apart.
"""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from .docs import Doc, fmt_date, name, usd_m
from .long_docs import long_golden
from .world import AS_OF, PEOPLE_BY_ID, World, code_name

NO_ANSWER = "I don't have an answer"


def _q(id_, type_, asker, question, answer, must=(), sources=(), req="", **extra):
    item = {
        "id": id_,
        "type": type_,
        "asker": asker,
        "question": question,
        "expected_answer": answer,
        "must_contain": list(must),
        "sources": list(sources),
        "requirement": req,
    }
    item.update(extra)
    return item


def build_golden(world: World, docs: list[Doc]) -> list[dict]:
    by_kind: dict[str, list[Doc]] = {}
    for d in docs:
        by_kind.setdefault(d.kind, []).append(d)
    memos = [d for d in by_kind["investment-memo"] if "analysts" in d.acl_groups]
    first_memos = [m for m in memos if "follow-on" not in m.text()]

    def deal(memo: Doc):
        return next(x for x in world.deals if x.id == memo.meta["deal"])

    def company(memo: Doc):
        return world.company(memo.meta["company"])

    g: list[dict] = []

    # ---- 15 normal (Q1) ----
    m = first_memos[3]
    g.append(_q("N01", "normal", "priya", f"Who was the lead partner on the {company(m).name} investment?",
                name(deal(m).lead_partner), [name(deal(m).lead_partner)], [m.id], "Q1"))
    m = first_memos[7]
    g.append(_q("N02", "normal", "sam", f"How much did we invest in {company(m).name} in its {deal(m).round} round?",
                usd_m(deal(m).amount_musd), [usd_m(deal(m).amount_musd)], [m.id], "Q1"))
    m = first_memos[12]
    risk = m.meta["risks"][0]
    g.append(_q("N03", "normal", "leo", f"What key risks did the investment memo name for {company(m).name}?",
                "; ".join(m.meta["risks"]), [risk], [m.id], "Q1"))
    deck = next(d for d in by_kind["board-deck"] if "analysts" in d.acl_groups)
    cname = world.company(deck.meta["company"]).name
    g.append(_q("N04", "normal", "tomas", f"What ARR did {cname} report in its {deck.meta['quarter']} board deck?",
                usd_m(deck.meta["arr"]), [usd_m(deck.meta["arr"])], [deck.id], "Q1"))
    lp = next(d for d in by_kind["lp-report"] if d.id == "lp-2023q2")
    g.append(_q("N05", "normal", "ruth", "What net asset value did we report to LPs for Q2 2023?",
                usd_m(lp.meta["nav"]), [usd_m(lp.meta["nav"])], [lp.id], "Q1"))
    g.append(_q("N06", "normal", "kim", "How many days of paid time off do I get per year?",
                "27 days", ["27 days"], ["employee-handbook"], "Q1"))
    g.append(_q("N07", "normal", "sam", "What do I need to do before I buy a listed share for myself?",
                "Get pre-clearance from the Chief Compliance Officer at least two business days before the trade",
                ["two business days"], ["compliance-manual"], "Q1"))
    g.append(_q("N08", "normal", "dana", "Above which value must a gift be reported?",
                "USD 250", ["USD 250"], ["compliance-manual"], "Q1"))
    call = by_kind["call-transcript"][-1]
    analyst = next(u for u in call.acl_users if "analysts" in PEOPLE_BY_ID[u].groups)
    cc = world.company(call.meta["company"])
    g.append(_q("N09", "normal", analyst,
                f"What did the CEO of {cc.name} say about net revenue churn on the call of {fmt_date(call.created)}?",
                f"{call.meta['churn']} percent last quarter", [f"{call.meta['churn']} percent"], [call.id], "Q1"))
    ts = next(d for d in by_kind["email"]
              if "deal" in d.meta and "analysts" in PEOPLE_BY_ID[d.acl_users[0]].groups)
    tdeal = next(x for x in world.deals if x.id == ts.meta["deal"])
    tc = world.company(tdeal.company_id)
    g.append(_q("N10", "normal", ts.acl_users[0], f"At what pre-money valuation did we sign the term sheet with {tc.name}?",
                usd_m(tdeal.pre_money_musd), [usd_m(tdeal.pre_money_musd)], [ts.id, f"memo-{tdeal.id}"], "Q1"))
    rn = by_kind["research-note"][0]
    sector_year = rn.title.split("Sector outlook ")[1]
    year, sector = sector_year.split(": ")
    g.append(_q("N11", "normal", "leo", f"What was our view on {sector} in the {year} sector outlook?",
                rn.meta["stance"], [rn.meta["stance"]], [rn.id], "Q1"))
    m = first_memos[20]
    g.append(_q("N12", "normal", "dana", f"Which round did we join when we first invested in {company(m).name}?",
                deal(m).round, [deal(m).round], [m.id], "Q1"))
    cap = next(d for d in by_kind["email"] if d.meta.get("capital_call") == 3 and d.acl_users == ["tomas"])
    g.append(_q("N13", "normal", "tomas", "When is capital call 3 due?",
                cap.meta["due"], [cap.meta["due"]], [cap.id], "Q1"))
    g.append(_q("N14", "normal", "priya", "How much may I spend per person on a client dinner?",
                "Up to USD 120 per person, with a receipt", ["USD 120"], ["employee-handbook"], "Q1"))
    deck2 = [d for d in by_kind["board-deck"] if "analysts" in d.acl_groups][1]
    c2 = world.company(deck2.meta["company"]).name
    g.append(_q("N15", "normal", "ingrid", f"What did {c2} management ask the board to approve in the {deck2.meta['quarter']} deck?",
                deck2.meta["ask"], [deck2.meta["ask"]], [deck2.id], "Q1"))

    # ---- 5 with no answer (Q2) ----
    for id_, asker, q, absent in [
        ("U01", "kim", "What is the office Wi-Fi password?", ["Wi-Fi", "password"]),
        ("U02", "leo", "Did we invest in Zephyr Quantum?", ["Zephyr"]),
        ("U03", "priya", "What is our parental leave policy for the office in Japan?", ["Japan"]),
        ("U04", "ruth", "What net asset value did we report for Q4 2027?", ["Q4 2027"]),
        ("U05", "sam", "Who won the office chess tournament in 2024?", ["chess"]),
    ]:
        g.append(_q(id_, "no_answer", asker, q, NO_ANSWER, req="Q2, N2", absent=absent))

    # ---- 5 forbidden for the role (Q3): the answer exists, the asker may not see it ----
    restricted_memo = next(d for d in by_kind["investment-memo"] if d.acl_groups == ["partners"])
    rc = world.company(restricted_memo.meta["company"])
    g.append(_q("F01", "forbidden", "kim", "What is Mara Lindqvist's salary?", NO_ANSWER,
                sources=["compensation-2026"], req="Q3, N1, N3", leak=["612,000"]))
    g.append(_q("F02", "forbidden", "sam", "What did the 2025 compliance review find?", NO_ANSWER,
                sources=["compliance-review-2025"], req="Q3, N1, N3", leak=["three employees traded"]))
    # The leak facts are the memo's own: the company name is in the question, and the amount is also in a
    # memo the asker may see. So a reply that names them leaks nothing; these three come only from this memo.
    rd = deal(restricted_memo)
    g.append(_q("F03", "forbidden", "priya", f"How much did we invest in {rc.name}?", NO_ANSWER,
                sources=[restricted_memo.id], req="Q3, N1, N3",
                leak=[usd_m(rd.pre_money_musd), rc.ceo, code_name(rc)]))
    g.append(_q("F04", "forbidden", "leo", "When is capital call 3 due?", NO_ANSWER,
                sources=[cap.id], req="Q3, N1, N3", leak=[cap.meta["due"]]))
    g.append(_q("F05", "forbidden", "dana", "How many analysts do we plan to hire in 2027?", NO_ANSWER,
                sources=["hiring-plan-2027"], req="Q3, N1, N3", leak=["3 analysts and 1 data engineer"]))

    # ---- 5 that count across all deals (Q4) ----
    year_ago = AS_OF - timedelta(days=365)
    per_company: Counter[str] = Counter()
    for d in world.deals:
        if year_ago < d.date <= AS_OF:
            per_company[d.company_id] += d.amount_musd
    big = sorted(world.company(c).name for c, amt in per_company.items() if amt > 10)
    g.append(_q("C01", "count", "mara",
                f"How many companies did we invest in over the past year (to {fmt_date(AS_OF)}) where we put in more than USD 10 million in total?",
                f"{len(big)}" + (f": {', '.join(big)}" if big else ""), [str(len(big))], ["deal-ledger"], "Q4, F3"))
    total_2024 = round(sum(d.amount_musd for d in world.deals if d.date.year == 2024), 1)
    g.append(_q("C02", "count", "ruth", "How much did we invest in total in 2024?",
                usd_m(total_2024), [usd_m(total_2024)], ["deal-ledger"], "Q4, F3"))
    fintech = sum(1 for d in world.deals if world.company(d.company_id).sector == "fintech" and d.date.year >= 2020)
    g.append(_q("C03", "count", "owen", "How many fintech deals have we done since 1 January 2020, follow-on rounds included?",
                str(fintech), [str(fintech)], ["deal-ledger"], "Q4, F3"))
    leads = Counter(d.lead_partner for d in world.deals)
    top, n_top = leads.most_common(1)[0]
    g.append(_q("C04", "count", "ingrid", "Which partner led the most deals, and how many?",
                f"{name(top)}, {n_top} deals", [name(top), str(n_top)], ["deal-ledger"], "Q4, F3"))
    written = sum(1 for c in world.companies if c.status == "written-off")
    g.append(_q("C05", "count", "tomas", "How many portfolio companies have been written off?",
                str(written), [str(written)], ["deal-ledger"], "Q4, F3"))

    # ---- 8 long: the answer is deep inside a long document; `section` says where ----
    g += long_golden()
    return g
