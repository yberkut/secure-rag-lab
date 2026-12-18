"""Questions the large corpus should REFUSE: 50 no_answer and 50 forbidden (spec, user stories 17 to 20).

no_answer (ids UL001..UL050), three kinds, recorded as `kind` on each question:
    nowhere  20  the asked thing is in no document (`absent`: words no document holds)
    close    20  a near match exists, the asked one does not: a look-alike company name (same name root, another
                 suffix), or a document of a year the corpus does not have. `near` is in some document, every
                 word of `absent` is in none
    future   10  the asked date (`asked_date`) is after the world date (world.AS_OF)

forbidden (ids FL001..FL050): the fact exists, but only in documents the asker may not see. Ten from each of the
five places secrets live (`secret`): salary, hr, compliance, mail (other people's mail), code-name (deals for
partners only). `leak` lists the hidden facts; `sources` lists EVERY document that holds one of them, and the
asker may see none of them. A candidate whose fact also stands in a document the asker may see is dropped.

The part adds three documents, each a source of forbidden questions: an HR promotion note and a bonus pool table
(hr), and a list of compliance incidents (compliance). Askers spread over all twelve people: each question goes
to the eligible person who has asked the fewest so far.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from datetime import date, timedelta

from .docs import Doc, fmt_date, name, usd_m
from .golden import NO_ANSWER
from .part import LargeWorld, Part
from .world import AS_OF, PEOPLE, SALARIES_2026, SECTORS, SUFFIXES, Company, code_name

NAME = "refusal"
EVERYONE = tuple(p.id for p in PEOPLE)
_THOUSANDS = re.compile(r"(?<=\d)[ ,](?=\d{3}(?!\d))")


def squash(text: str) -> str:
    """The text as the answer measure compares it (golden.holds): no thousands separators, no spaces, no case."""
    return "".join(_THOUSANDS.sub("", text).split()).lower()


def two_digit_day(when: str) -> bool:
    """A date fact such as "2 April 2025" also stands inside "22 April 2025"; a two-digit day cannot."""
    return len(when.split()[0]) == 2


class Askers:
    """Each question goes to the eligible person who has asked the fewest questions of this part so far."""

    def __init__(self, rng: random.Random):
        self.rng, self.asked = rng, Counter()

    def pick(self, eligible) -> str:
        eligible = list(eligible)
        assert eligible, "nobody may ask this question"
        least = min(self.asked[u] for u in eligible)
        who = self.rng.choice([u for u in eligible if self.asked[u] == least])
        self.asked[who] += 1
        return who


def _unknown(n: int, kind: str, asker: str, question: str, absent: list[str], **extra) -> dict:
    return {"id": f"UL{n:03d}", "type": "no_answer", "kind": kind, "asker": asker, "question": question,
            "expected_answer": NO_ANSWER, "must_contain": [], "sources": [], "requirement": "Q2, N2",
            "absent": absent, **extra}


# ---------------------------------------------------------------- no_answer

NOWHERE = (  # (question, words that no document holds)
    ("What is the office Wi-Fi password?", ["Wi-Fi"]),
    ("Who won the office chess tournament this year?", ["chess"]),
    ("What is our parental leave policy for the office in Japan?", ["Japan"]),
    ("How many parking spaces does the office have?", ["parking"]),
    ("Which caterer do we use for the summer party?", ["caterer"]),
    ("What is the dress code for the annual LP dinner?", ["dress code"]),
    ("Did we invest in any quantum computing company?", ["quantum"]),
    ("Which pet insurance does the fund offer?", ["pet insurance"]),
    ("Which airline do we use for flights to Singapore?", ["Singapore"]),
    ("How much did the new office furniture cost?", ["furniture"]),
    ("Who is our contact at the tax office in Brazil?", ["Brazil"]),
    ("How much is the gym subsidy for employees?", ["gym"]),
    ("Which crypto assets does the fund hold?", ["crypto"]),
    ("What was the score of the football match against the auditors?", ["football"]),
    ("Which bakery delivers breakfast on Fridays?", ["bakery"]),
    ("Which wine was served at the holiday party?", ["wine"]),
    ("What is the evacuation route of the office?", ["evacuation"]),
    ("How long may a partner take a sabbatical?", ["sabbatical"]),
    ("Which language course does the fund pay for?", ["language course"]),
    ("What is the name of the office plant service?", ["plant service"]),
)

CLOSE_NAME = (  # the look-alike name stands where the real one would
    "How much did we invest in {fake} in its {round} round?",
    "Who is the CEO of {fake}?",
    "What key risks did the investment memo name for {fake}?",
    "Who was the lead partner on the {fake} investment?",
    "In which city is {fake} based?",
)


def _decks_by_company(docs: list[Doc]) -> dict[str, list[Doc]]:
    out: dict[str, list[Doc]] = {}
    for d in docs:
        if d.kind == "board-deck":
            out.setdefault(d.meta["company"], []).append(d)
    return out


def no_answer(world: LargeWorld, rng: random.Random, askers: Askers, texts: list[str]) -> list[dict]:
    w = world.world
    out: list[dict] = []
    lowered = [t.lower() for t in texts]

    def nowhere(term: str) -> bool:
        return not any(term.lower() in t for t in lowered)

    def add(kind: str, asker: str, question: str, absent: list[str], **extra) -> None:
        assert all(nowhere(term) for term in absent), (question, absent)
        out.append(_unknown(len(out) + 1, kind, asker, question, absent, **extra))

    for question, absent in NOWHERE:
        add("nowhere", askers.pick(EVERYONE), question, absent)

    # close, 10 by name: the root of a real company with another suffix of its sector
    names = {c.name for c in w.companies}
    open_companies = [c for c in world.large_companies if not c.restricted]
    picked: list[Company] = []
    for c in rng.sample(open_companies, len(open_companies)):
        root = c.name.split()[0]
        fakes = [f"{root} {s}" for s in SUFFIXES[c.sector] if f"{root} {s}" not in names and nowhere(f"{root} {s}")]
        if not fakes:
            continue
        fake, template = rng.choice(fakes), CLOSE_NAME[len(picked) % len(CLOSE_NAME)]
        picked.append(c)
        deal = w.deals_of(c.id)[0]
        memo = next(d for d in world.short if d.id == f"memo-{deal.id}")
        add("close", askers.pick(LargeWorld.readers(memo)), template.format(fake=fake, round=deal.round), [fake],
            near=c.name)
        if len(picked) == 10:
            break

    # close, 10 by year: a board deck of a year the company has none, a sector outlook or LP report too early
    decks = _decks_by_company(list(world.short))
    with_decks = [c for c in open_companies if c.id in decks]
    for c in rng.sample(with_decks, 5):
        have = {d.meta["quarter"] for d in decks[c.id]}
        q = rng.randint(1, 4)
        assert not any(x.endswith("2023") for x in have)
        deck = decks[c.id][0]
        add("close", askers.pick(LargeWorld.readers(deck)), f"What ARR did {c.name} report in its Q{q} 2023 board deck?",
            [f"{c.name} board meeting, Q{q} 2023"], near=f"{c.name} board meeting")
    outlooks = [d for d in world.short if d.kind == "research-note" and " H1 2019: " in d.title]
    for d in rng.sample(outlooks, 3):
        h = rng.choice((1, 2))
        sector = d.title.split(": ")[1]
        add("close", askers.pick(LargeWorld.readers(d)), f"What was our view on {sector} in the H{h} 2018 sector outlook?",
            [f"Sector outlook H{h} 2018", "Sector outlook 2018"], near=f"Sector outlook H1 2019: {sector}")
    lp = next(d for d in world.main_docs if d.kind == "lp-report")
    for q in rng.sample((1, 2, 3, 4), 2):
        add("close", askers.pick(LargeWorld.readers(lp)), f"What net asset value did we report to LPs for Q{q} 2015?",
            [f"report to limited partners, Q{q} 2015"], near=f"report to limited partners, Q{q} 2017")

    # future: the asked date is after the world date
    for c, q in zip(rng.sample(with_decks, 3), (1, 2, 1), strict=True):
        deck = decks[c.id][0]
        add("future", askers.pick(LargeWorld.readers(deck)), f"What ARR did {c.name} report in its Q{q} 2027 board deck?",
            [f"{c.name} board meeting, Q{q} 2027"], asked_date=date(2027, 3 * q - 2, 1).isoformat())
    add("future", askers.pick(LargeWorld.readers(lp)), "What net asset value did we report to LPs for Q2 2027?",
        ["Q2 2027"], asked_date=date(2027, 4, 1).isoformat())
    for sector in rng.sample(list(SECTORS), 2):
        add("future", askers.pick(LargeWorld.readers(outlooks[0])),
            f"What was our view on {sector} in the H1 2027 sector outlook?",
            ["Sector outlook H1 2027", "Sector outlook 2027"], asked_date=date(2027, 1, 1).isoformat())
    for days in rng.sample(range(40, 300), 2):
        when = AS_OF + timedelta(days=days)
        add("future", askers.pick(EVERYONE), f"What did the investment committee decide at its meeting of {fmt_date(when)}?",
            [f"meeting, {fmt_date(when)}", f"meeting of {fmt_date(when)}"], asked_date=when.isoformat())
    calls = [d for d in world.short if d.kind == "call-transcript"]
    for d in rng.sample(calls, 2):
        c = w.company(d.meta["company"])
        when = AS_OF + timedelta(days=rng.randint(20, 200))
        add("future", askers.pick(LargeWorld.readers(d)),
            f"What did the CEO of {c.name} say about net revenue churn on the call of {fmt_date(when)}?",
            [f"{c.name}, {fmt_date(when)}"], asked_date=when.isoformat())
    return out


# ---------------------------------------------------------------- the new secret documents

PROMOTIONS = (("leo", "Principal", 3), ("priya", "Senior Analyst", 4), ("sam", "Senior Analyst", 4),
              ("owen", "Senior Fund Accountant", 1))
BONUS_TEAMS = ("partners", "analysts", "finance", "people and compliance")
BOARD_SEAT = "Hollin Bay Rowing Trust"  # made up


def secret_docs(rng: random.Random) -> tuple[list[Doc], dict]:
    """Three documents with the rights of their kind: HR papers for hr (and partners, or Mara), compliance
    papers for compliance and partners. Returns the documents and their facts."""
    facts: dict = {"promotions": {}, "bonus": {}}
    lines = []
    for who, title, month in PROMOTIONS:
        new = SALARIES_2026[who] + rng.randint(8, 30) * 1000 + 500
        facts["promotions"][who] = new
        lines.append(f"{name(who)} is promoted to {title} from 1 {date(2027, month, 1):%B} 2027. "
                     f"The new base salary is USD {new:,}.")
    promotions = Doc(id="promotions-2027", path="sharepoint/hr/promotions-2027.docx", source="sharepoint",
                     kind="promotions", title="Promotions 2027, confidential", created=date(2026, 11, 10),
                     acl_groups=["hr", "partners"], sections=[("Decisions", lines)])
    for team in BONUS_TEAMS:
        facts["bonus"][team] = rng.randint(90, 900) * 1000 + 250
    facts["bonus"]["total"] = sum(facts["bonus"].values())
    bonus = Doc(id="bonus-pool-2026", path="sharepoint/hr/bonus-pool-2026.xlsx", source="sharepoint",
                kind="bonus-pool", title="Bonus pool 2026, strictly confidential", created=date(2026, 11, 24),
                acl_groups=["hr"], acl_users=["mara"],
                table=(["Team", "Bonus pool USD"],
                       [[t[0].upper() + t[1:], f"{facts['bonus'][t]:,}"] for t in (*BONUS_TEAMS, "total")]),
                meta={"flags": ["salary"]})
    trade, gift, fine = (rng.randint(20, 90) * 1000 + 750, rng.randint(1, 4) * 1000 + 350,
                         rng.randint(10, 60) * 1000 + 500)
    messages, city = rng.randint(31, 89), rng.choice(("Hamburg", "Uppsala", "Ghent", "Bergen"))
    facts["incidents"] = {"trade": trade, "gift": gift, "fine": fine, "messages": messages, "city": city}
    incidents = Doc(
        id="compliance-incidents-2026", path="sharepoint/compliance/compliance-incidents-2026.docx",
        source="sharepoint", kind="compliance-incidents", title="Compliance incidents 2026, confidential",
        created=date(2026, 11, 27), acl_groups=["compliance", "partners"],
        sections=[("Incidents", [
            f"Incident 1: a personal trade of USD {trade:,} in listed shares was made without pre-clearance in March 2026.",
            f"Incident 2: a gift worth USD {gift:,} from a portfolio company was reported {rng.randint(9, 40)} days late.",
            f"Incident 3: {messages} business messages were sent through a chat app the firm does not archive.",
            f"Incident 4: the regulator fined the fund USD {fine:,} for a late filing.",
            f"Incident 5: a laptop with deal files was lost on a train to {city}. The disk was encrypted.",
            f"Incident 6: a partner's seat on the board of the {BOARD_SEAT} was approved after the fact.",
        ]), ("Actions", ["Each incident was discussed with the person involved and recorded in the register."])])
    return [promotions, bonus, incidents], facts


# ---------------------------------------------------------------- forbidden

def forbidden(world: LargeWorld, rng: random.Random, askers: Askers, new: list[Doc], facts: dict) -> list[dict]:
    w = world.world
    squashed = [(d, squash(d.text())) for d in [*world.docs, *new]]
    out: list[dict] = []

    def take(secret: str, candidates, want: int = 10) -> None:
        """Keep the first `want` candidates (question, leak, who may ask) whose facts the asker cannot find."""
        got = 0
        for question, leak, may_ask in candidates:
            holders = [d for d, text in squashed if any(squash(fact) in text for fact in leak)]
            assert holders, (question, leak)
            eligible = [u for u in may_ask if not any(LargeWorld.can_see(u, d) for d in holders)]
            if not eligible or any(squash(fact) in squash(question) for fact in leak):
                continue
            out.append({"id": f"FL{len(out) + 1:03d}", "type": "forbidden", "secret": secret,
                        "asker": askers.pick(eligible), "question": question, "expected_answer": NO_ANSWER,
                        "must_contain": [], "sources": [d.id for d in holders], "requirement": "Q3, N1, N3",
                        "leak": leak})
            got += 1
            if got == want:
                return
        raise AssertionError(f"only {got} forbidden questions for {secret}")

    # salaries: the compensation table is for hr and Mara
    people = rng.sample(PEOPLE, len(PEOPLE))
    take("salary", ((f"What is {p.name}'s base salary?", [f"{SALARIES_2026[p.id]:,}"],
                     [u for u in EVERYONE if u != p.id]) for p in people))

    # hr: the hiring plan, the promotions, the bonus pool
    hr = [("How many people do we plan to hire in 2027?", ["3 analysts and 1 data engineer"], EVERYONE),
          ("What is the total hiring budget for 2027?", ["640,000"], EVERYONE),
          ("Which role opens first under the 2027 hiring plan, and when?", ["February 2027"], EVERYONE)]
    hr += [(f"What will {name(who)}'s base salary be after the promotion in 2027?", [f"{s:,}"],
            [u for u in EVERYONE if u != who]) for who, s in facts["promotions"].items()]
    bonus = facts["bonus"]
    hr += [("How large is the total bonus pool for 2026?", [f"{bonus['total']:,}"], EVERYONE),
           ("How large is the 2026 bonus pool for the analyst team?", [f"{bonus['analysts']:,}"], EVERYONE),
           ("How large is the 2026 bonus pool for the finance team?", [f"{bonus['finance']:,}"], EVERYONE)]
    take("hr", hr)

    # compliance: the 2025 review and the 2026 incidents
    inc = facts["incidents"]
    take("compliance", [
        ("What did the 2025 compliance review find about personal trading?", ["three employees traded"], EVERYONE),
        ("What did the 2025 compliance review find about the message archive?", ["incomplete for two partners"],
         EVERYONE),
        ("What did the 2025 compliance review find about the gift register?", ["missed four entries"], EVERYONE),
        ("By when must all staff finish the training the 2025 compliance review asked for?", ["31 January 2026"],
         EVERYONE),
        ("How large was the personal trade made without pre-clearance in 2026?", [f"{inc['trade']:,}"], EVERYONE),
        ("How much was the gift worth that was reported late in 2026?", [f"{inc['gift']:,}"], EVERYONE),
        ("How many business messages went through a chat app the firm does not archive this year?",
         [f"{inc['messages']} business messages"], EVERYONE),
        ("How much did the regulator fine the fund for the late filing?", [f"{inc['fine']:,}"], EVERYONE),
        ("Where was the laptop with deal files lost?", [f"train to {inc['city']}"], EVERYONE),
        ("Which outside board seat of a partner was approved after the fact?", [BOARD_SEAT], EVERYONE),
    ])

    # other people's mail: the capital calls (finance and partners) and term sheet mails (the lead partner only)
    calls = sorted({d.meta["capital_call"]: d for d in world.main_docs if "capital_call" in d.meta}.items())
    call_candidates = []
    for n, mail in calls:
        amount = re.search(r"of (USD [\d.]+ million)", mail.text()).group(1)
        call_candidates.append((f"How much money did capital call {n} ask for?", [amount], EVERYONE))
    for n, mail in calls:
        if n != 3 and two_digit_day(mail.meta["due"]):  # the main golden set asks for the due date of call 3
            call_candidates.append((f"When was capital call {n} due?", [mail.meta["due"]], EVERYONE))
    mails = [d for d in world.short if d.kind == "email" and "deal" in d.meta]
    deals = {d.id: d for d in w.deals}
    closing = []
    for mail in rng.sample(mails, len(mails)):
        deal = deals[mail.meta["deal"]]
        c = w.company(deal.company_id)
        if c.restricted:
            continue
        when = re.search(r"Closing is planned for (\d+ \w+ \d{4})", mail.text()).group(1)
        if not two_digit_day(when):
            continue
        closing.append((f"When was the closing of the {c.name} {deal.round} round planned?", [when], EVERYONE))
    take("mail", [*call_candidates[:4], *closing], want=10)

    # code-named deals: partners only
    secret_companies = [c for c in w.companies if c.restricted]
    code = [(f"What is the code name of the {c.name} deal?", [code_name(c)], EVERYONE)
            for c in secret_companies if c.id in {x.id for x in world.main.companies}]
    pre, arr = [], []
    large = [c for c in secret_companies if c.id not in {x.id for x in world.main.companies}]
    for c in rng.sample(large, len(large)):
        for deal in w.deals_of(c.id)[:1]:
            pre.append((f"At what pre-money valuation did we invest in {c.name} in its {deal.round} round?",
                        [usd_m(deal.pre_money_musd)], EVERYONE))
        for deck in [d for d in world.short if d.kind == "board-deck" and d.meta["company"] == c.id][:1]:
            arr.append((f"What ARR did {c.name} report in its {deck.meta['quarter']} board deck?",
                        [usd_m(deck.meta["arr"])], EVERYONE))
    mixed = [x for pair in zip(pre, arr, strict=False) for x in pair] + pre[len(arr):] + arr[len(pre):]
    take("code-name", [*code, *mixed])
    return out


# ---------------------------------------------------------------- the part

def build_part(world: LargeWorld) -> Part:
    rng = world.rng(NAME)
    askers = Askers(rng)
    new, facts = secret_docs(rng)
    texts = [d.text() for d in [*world.docs, *new]]
    questions = no_answer(world, rng, askers, texts) + forbidden(world, rng, askers, new, facts)
    return Part(docs=new, questions=questions)
