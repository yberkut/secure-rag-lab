"""Multi-hop questions for the LARGE corpus (ticket 05): the answer needs two documents.

Each question comes with a PAIR of new short documents, joined by a BRIDGE: a word that both documents hold and
the question does not. The first document names the bridge and one fact of the answer; the second document holds
the other fact under the bridge, and does not name the company of the question. So neither document alone holds
the whole answer, and the second one is found only through the first.

Three families, five questions each:
    code-name   deal intake note (company -> code name, lead partner) and the investment committee decision
                (code name -> approved amount). The committee writes only the code name.
    founder     founder background check (company -> CEO, the company the CEO founded before) and an exit note
                on that earlier company (-> its sale price).
    hosting     hosting review (company -> CTO, hosting provider) and the provider's incident report
                (-> how long the outage lasted).

Rights follow the corpus: deal papers are for the deal team (partners and analysts), research and IT papers
for wider groups. Everything is invented; any match with a real company or person is chance.
"""

from __future__ import annotations

from datetime import date, timedelta

from .docs import Doc, fmt_date, name, usd_m
from .large import acl, slug
from .part import LargeWorld, Part
from .world import (
    ANALYSTS,
    CEO_FIRST,
    CEO_LAST,
    CITIES,
    PARTNERS,
    ROUNDS,
    SECTORS,
    Company,
    code_name,
)

PER_FAMILY = 5
CODE_NAMES = ("Project Heron", "Project Kestrel", "Project Plover", "Project Bittern", "Project Merganser")
EARLIER = ("Tessaly Systems", "Brightmoor Labs", "Quorrel Software", "Vantry Networks", "Hollins Data")
BUYERS = ("Ardent Holdings", "Corvane Group", "Mistral Ridge Partners", "Belgrave Industries", "Saxton Corp")
PROVIDERS = ("Nimbara Cloud", "Stratovel Hosting", "Kervane Compute", "Orlith Cloud", "Trevanne Data Centers")
REGIONS = ("Frankfurt", "Dublin", "Stockholm", "Warsaw", "Madrid")
CONDITIONS = ("a seat on the board", "a larger option pool before closing", "a clean audit of the 2025 accounts",
              "the founders sign a four-year vesting plan", "a cap on the burn rate for the next year")


def _question(qid: int, family: str, asker: str, question: str, facts: list[str], first: Doc, second: Doc,
              bridge: str) -> dict:
    return {"id": f"ML{qid:03d}", "type": "multi_hop", "family": family, "asker": asker, "question": question,
            "expected_answer": "; ".join(facts), "must_contain": facts, "sources": [first.id, second.id],
            "requirement": "Q1, multi-hop", "bridge": bridge}


def build_part(world: LargeWorld) -> Part:
    rng = world.rng("multihop")
    roots = {c.name.split()[0] for c in world.world.companies}
    taken = {code_name(c) for c in world.world.companies}
    for label in (*EARLIER, *BUYERS, *PROVIDERS):
        assert label.split()[0] not in roots, label
    assert not set(CODE_NAMES) & taken

    rounds = {}  # company -> the index of its last round in ROUNDS
    for d in world.world.deals:
        rounds[d.company_id] = max(rounds.get(d.company_id, 0), ROUNDS.index(d.round))
    # active, open to analysts, and with a next round still to come
    pool = [c for c in world.large_companies
            if not c.restricted and c.status == "active" and rounds[c.id] < len(ROUNDS) - 1]
    picks = rng.sample(pool, 3 * PER_FAMILY)
    part = Part()

    def add(first: Doc, second: Doc, family: str, question: str, facts: list[str], bridge: str) -> None:
        both = [u for u in LargeWorld.readers(first) if LargeWorld.can_see(u, second)]
        part.docs += [first, second]
        part.questions.append(_question(len(part.questions) + 1, family, rng.choice(both), question, facts,
                                        first, second, bridge))

    for c, code in zip(picks[:PER_FAMILY], CODE_NAMES, strict=True):
        round_ = ROUNDS[rounds[c.id] + 1]  # the round after its last one
        partner, analyst = rng.choice(PARTNERS), rng.choice(ANALYSTS)
        intake_day = date(2026, rng.randint(7, 9), rng.randint(1, 28))
        decided = intake_day + timedelta(days=rng.randint(20, 45))
        amount = round(rng.uniform(4, 30) * 2) / 2
        code_slug = code.lower().replace(" ", "-")
        intake = Doc(
            id=f"intake-{slug(c)}", path=f"sharepoint/deals/{slug(c)}/intake-{code_slug}.docx", source="sharepoint",
            kind="deal-intake", title=f"Deal intake: {c.name}, {round_}", created=intake_day, acl_groups=acl(c),
            sections=[("Summary", [(f"{c.name}, a {c.sector} company based in {c.city}, asks us to lead its "
                                   f"{round_} round."),
                                   (f"Inside the fund the deal runs under the code name {code}. The investment "
                                   f"committee papers use only the code name.")]),
                      ("Deal team", [f"Lead partner: {name(partner)}. Deal analyst: {name(analyst)}."]),
                      ("Next step", ["The deal goes to the investment committee after the first diligence."])],
            meta={"company": c.id, "code": code})
        decision = Doc(
            id=f"ic-decision-{code_slug}", path=f"sharepoint/committee/decisions/{decided.isoformat()}-{code_slug}.docx",
            source="sharepoint", kind="committee-decision", title=f"Investment committee decision: {code}",
            created=decided, acl_groups=["partners", "analysts"],
            sections=[("Decision", [(f"On {fmt_date(decided)} the investment committee discussed {code}, a "
                                    f"{round_} round."),
                                    f"The committee approved an investment of {usd_m(amount)}.",
                                    f"Condition: {rng.choice(CONDITIONS)}."]),
                      ("Votes", ["Three votes for, none against."]),
                      ("Next step", ["Closing is expected in the first quarter of 2027."])],
            meta={"code": code})
        add(intake, decision, "code-name",
            f"Who is the lead partner for the {round_} round of {c.name}, and how much did the investment committee "
            f"approve for that round?", [name(partner), usd_m(amount)], code)

    for c, earlier, buyer in zip(picks[PER_FAMILY:2 * PER_FAMILY], EARLIER, BUYERS, strict=True):
        sold = date(rng.randint(2018, 2023), rng.randint(1, 12), 1)
        price = round(rng.uniform(20, 300) * 2) / 2
        earlier_sector = rng.choice(list(SECTORS))
        checked = date(2026, rng.randint(1, 10), rng.randint(1, 28))
        check = Doc(
            id=f"founder-check-{slug(c)}", path=f"sharepoint/deals/{slug(c)}/founder-check.docx", source="sharepoint",
            kind="founder-check", title=f"Founder background check: {c.name}", created=checked, acl_groups=acl(c),
            sections=[("Founder", [f"{c.ceo} is the founder and CEO of {c.name}.",
                                   (f"Before {c.name}, {c.ceo} founded {earlier}, a {earlier_sector} company, and "
                                   f"led it as CEO until its sale.")]),
                      ("References", ["Two former board members gave positive references.",
                                      "No legal claims were found."])],
            meta={"company": c.id, "earlier": earlier})
        exit_note = Doc(
            id=f"exit-note-{slug_of(earlier)}", path=f"sharepoint/research/exits/{slug_of(earlier)}.docx",
            source="sharepoint", kind="exit-note", title=f"Exit note: {earlier}", created=sold + timedelta(days=20),
            acl_groups=["partners", "analysts"],
            sections=[("Exit", [(f"{earlier}, a {earlier_sector} company from {rng.choice(CITIES)}, was sold to "
                                f"{buyer} in {sold:%B %Y}."),
                                f"The price was {usd_m(price)}, about {rng.randint(4, 12)} times its revenue."]),
                      ("Why we keep it", [f"{FUND_NOTE} The note is kept as a reference for exit prices."])],
            meta={"company": earlier})
        add(check, exit_note, "founder",
            f"Who is the CEO of {c.name}, and for how much was the company this CEO founded before sold?",
            [c.ceo, usd_m(price)], earlier)

    for c, provider, region in zip(picks[2 * PER_FAMILY:], PROVIDERS, REGIONS, strict=True):
        cto = _cto(rng, c)
        hours = rng.randint(3, 30)
        reviewed = date(2026, rng.randint(1, 10), rng.randint(1, 28))
        down = date(rng.choice((2025, 2026)), rng.randint(1, 11), rng.randint(1, 28))
        review = Doc(
            id=f"hosting-review-{slug(c)}", path=f"sharepoint/deals/{slug(c)}/hosting-review.docx",
            source="sharepoint", kind="hosting-review", title=f"Hosting review: {c.name}", created=reviewed,
            acl_groups=acl(c),
            sections=[("Setup", [f"{c.name} runs its product on {provider}, in the {region} region.",
                                 "Backups are kept in a second region."]),
                      ("Contact", [f"The review was done with {cto}, CTO of {c.name}."])],
            meta={"company": c.id, "provider": provider})
        incident = Doc(
            id=f"incident-{slug_of(provider)}-{down.isoformat()}",
            path=f"sharepoint/it/incidents/{down.isoformat()}-{slug_of(provider)}.pdf", source="sharepoint",
            kind="incident-report", title=f"Incident report: {provider} outage, {fmt_date(down)}", created=down,
            acl_groups=["all-staff"],
            sections=[("What happened", [f"{provider} had an outage on {fmt_date(down)}.",
                                         f"Services in the {region} region were down for {hours} hours."]),
                      ("What we do", ["Portfolio companies on this provider were asked to test their failover."])],
            meta={"provider": provider})
        add(review, incident, "hosting",
            f"Who is the CTO of {c.name}, and how long was the provider that hosts its product down in its last "
            f"outage?", [cto, f"{hours} hours"], provider)
    return part


FUND_NOTE = "We did not invest in this company."


def slug_of(label: str) -> str:
    return label.lower().replace(" ", "-")


def _cto(rng, c: Company) -> str:
    """A CTO who is not the CEO."""
    while (cto := f"{rng.choice(CEO_FIRST)} {rng.choice(CEO_LAST)}") == c.ceo:
        pass
    return cto
