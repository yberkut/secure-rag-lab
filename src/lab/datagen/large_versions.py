"""Version questions of the LARGE corpus (ticket 04, spec user story 14).

Ten papers exist in two versions, and the asker may read both: an older one and a newer one that replaces it.
The newer one holds the true answer; the older one holds a different value of the same fact. A question asks for
the fact with no word about versions, as a colleague would ("What is the fair value of our stake in X?").

    3 fund notices for all staff   a learning budget guideline (.pdf), a phone allowance guideline (.docx),
                                   the year-end office closure (.docx)
    3 fair-value sheets (.xlsx)    one company each; rights of the finance papers (partners, finance)
    2 cap tables (.xlsx)           one company each; rights of the deal papers (partners, analysts)
    2 mail updates (.eml)          a date or a place moved; only the mailbox owner reads them

Every value is checked against the core corpus, so the true answer stands in the newer document and nowhere else.
Question ids: VL001..VL010. Each question has `newer`, `older` and `stale` (the older value, a wrong answer).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date, timedelta

from .docs import Doc, first, fmt_date
from .large import acl, mail_meta, slug
from .part import LargeWorld, Part
from .world import ANALYSTS, FUND, PARTNERS, PEOPLE, ROUNDS, Company

VENUES = ("Hollin Lodge", "Brackmoor Hall", "Kestrel Point Inn", "Ashwell Manor", "Fernby House",
          "Lowmere Retreat")
METHODS = ("last round price", "revenue multiple of listed peers", "discounted cash flow")


class Values:
    """Draws values that stand nowhere else: not in the core corpus and not in another version document."""

    def __init__(self, rng: random.Random, core_text: str):
        self.rng, self.core_text, self.used = rng, core_text, set()

    def free(self, value: str) -> bool:
        squeezed = "".join(value.split()).lower()
        return value not in self.core_text and all(squeezed not in u and u not in squeezed for u in self.used)

    def one(self, draw: Callable[[random.Random], str]) -> str:
        while not self.free(value := draw(self.rng)):
            pass
        self.used.add("".join(value.split()).lower())
        return value

    def pair(self, draw: Callable[[random.Random], str]) -> tuple[str, str]:
        """(older value, newer value): two different values, both free."""
        return self.one(draw), self.one(draw)


def _version_line(n: int, created: date, older: date | None) -> str:
    replaces = f" It replaces version 1 of {fmt_date(older)}." if older else ""
    return f"Version {n}, issued {fmt_date(created)}.{replaces}"


def _question(n: int, asker: str, question: str, new: str, old: str, older: Doc, newer: Doc) -> dict:
    return {"id": f"VL{n:03d}", "type": "version", "asker": asker, "question": question, "expected_answer": new,
            "must_contain": [new], "sources": [newer.id, older.id], "requirement": "Q1, current version",
            "newer": newer.id, "older": older.id, "stale": [old]}


def build_part(world: LargeWorld) -> Part:
    rng = world.rng("versions")
    values = Values(rng, "\n".join(d.text() for d in world.docs))
    everyone = [p.id for p in PEOPLE]
    docs: list[Doc] = []
    questions: list[dict] = []

    def add(older: Doc, newer: Doc, asker: str, question: str, new: str, old: str) -> None:
        docs.extend((older, newer))
        questions.append(_question(len(questions) + 1, asker, question, new, old, older, newer))

    # ---- fund notices for all staff
    def notice(key: str, ext: str, kind: str, title: str, dates: tuple[date, date], sections) -> tuple[Doc, Doc]:
        made = []
        for n, created in enumerate(dates, start=1):
            made.append(Doc(
                id=f"{key}-v{n}", path=f"sharepoint/{'office' if kind == 'office-notice' else 'policies'}/{key}-v{n}.{ext}",
                source="sharepoint", kind=kind, title=f"{title}, version {n}", created=created,
                acl_groups=["all-staff"],
                sections=[("Version", [_version_line(n, created, dates[0] if n == 2 else None)]), *sections[n - 1]]))
        return made[0], made[1]

    old, new = values.pair(lambda r: f"USD {r.randrange(1500, 4001, 50):,}")
    dates = (date(2025, 1, 13), date(2026, 9, 7))
    older, newer = notice("learning-budget-guideline", "pdf", "guideline", f"{FUND} learning budget guideline", dates, [
        [("Budget", [f"Each employee has a learning budget of {v} per year."]),
         ("What it covers", ["Courses, books and conference tickets count against the budget.",
                             "Unused budget does not carry over to the next year."]),
         ("How to claim", ["Send the receipt to finance with the name of the course."])] for v in (old, new)])
    add(older, newer, rng.choice(everyone), "How large is the yearly learning budget for each employee?", new, old)

    old, new = values.pair(lambda r: f"USD {r.randint(25, 95)} per month")
    dates = (date(2024, 4, 2), date(2026, 6, 15))
    older, newer = notice("phone-allowance-guideline", "docx", "guideline", f"{FUND} mobile phone allowance", dates, [
        [("Allowance", [f"Staff who use a private phone for work get {v}."]),
         ("Who may claim", ["Every employee with a work number on a private phone may claim it."]),
         ("Payment", ["The allowance is paid with the monthly salary."])] for v in (old, new)])
    add(older, newer, rng.choice(everyone), "How much is the mobile phone allowance?", new, old)

    old, new = values.pair(lambda r: fmt_date(date(2026, 12, r.randint(16, 24))))
    dates = (date(2026, 9, 1), date(2026, 11, 10))
    older, newer = notice("year-end-closure-2026", "docx", "office-notice", "Office notice: year-end closure 2026",
                          dates, [
        [("Closure", [f"The office is closed from {v} to 2 January 2027."]),
         ("During the closure", ["Urgent matters go to the partner on call.", "Mail is not read during the closure."])]
        for v in (old, new)])
    add(older, newer, rng.choice(everyone), "From which day is the office closed over the 2026 year end?", new, old)

    # ---- companies: fair-value sheets and cap tables, each company once
    pool = [c for c in world.large_companies if c.status == "active" and not c.restricted]
    picked = rng.sample(pool, 5)

    def fair_value(c: Company) -> None:
        old = values.one(lambda r: f"USD {r.uniform(4, 40):.2f} million")
        draft = float(old.split()[1])
        new = values.one(lambda r: f"USD {draft * r.uniform(0.75, 1.25):.2f} million")  # the audit moves it a little
        round_, method = rng.choice(ROUNDS[:3]), rng.choice(METHODS)
        made = []
        for n, (created, value, status) in enumerate(((date(2026, 10, 6), old, "draft"),
                                                     (date(2026, 11, 17), new, "final, after the audit review")),
                                                    start=1):
            version = f"{n} ({status})" + ("; replaces version 1 of 6 October 2026" if n == 2 else "")
            made.append(Doc(
                id=f"fair-value-{slug(c)}-v{n}", path=f"sharepoint/finance/valuations/{slug(c)}-fair-value-v{n}.xlsx",
                source="sharepoint", kind="valuation", title=f"Fair value of our stake: {c.name}, version {n}",
                created=created, acl_groups=["partners", "finance"],
                table=(["Company", "Instrument", "Fair value", "Method", "Valuation date", "Version"],
                       [[c.name, f"{round_} preferred shares", value, method, "30 September 2026", version]]),
                meta={"company": c.id}))
        add(made[0], made[1], rng.choice(LargeWorld.readers(made[0])),
            f"What is the fair value of our stake in {c.name}?", new, old)

    def cap_table(c: Company) -> None:
        def share(r: random.Random) -> str:
            return f"{r.uniform(8, 25):.1f} percent"

        old, new = values.pair(share)
        if float(new.split()[0]) > float(old.split()[0]):  # the newer version follows a new round: we own less
            old, new = new, old
        made = []
        for n, (created, ours) in enumerate(((date(2025, 11, 3), old), (date(2026, 10, 20), new)), start=1):
            while True:
                founders, others = round(rng.uniform(30, 55), 1), round(rng.uniform(10, 30), 1)
                pool_ = round(100 - founders - others - float(ours.split()[0]), 1)
                rows = [["Founders", f"{founders:.1f} percent"], [FUND, ours],
                        ["Other investors", f"{others:.1f} percent"], ["Option pool", f"{pool_:.1f} percent"]]
                cells = " ".join(v for _, v in rows[0:1] + rows[2:])
                if 5 <= pool_ <= 20 and old not in cells and new not in cells:
                    break
            rows.append(["Version", _version_line(n, created, date(2025, 11, 3) if n == 2 else None)])
            made.append(Doc(
                id=f"cap-table-{slug(c)}-v{n}", path=f"sharepoint/deals/{slug(c)}/cap-table-v{n}.xlsx",
                source="sharepoint", kind="cap-table", title=f"Cap table: {c.name}, version {n}", created=created,
                acl_groups=acl(c), table=(["Holder", "Ownership"], rows), meta={"company": c.id}))
        add(made[0], made[1], rng.choice(LargeWorld.readers(made[0])), f"What share of {c.name} do we own?", new, old)

    for c in picked[:3]:
        fair_value(c)
    for c in picked[3:]:
        cap_table(c)

    # ---- mail updates: a date or a place moved
    def mails(key: str, sender: str, owner: str, titles: tuple[str, str], bodies: tuple[str, str],
              dates: tuple[date, date]) -> tuple[Doc, Doc]:
        made = []
        for n, (title, body, created) in enumerate(zip(titles, bodies, dates), start=1):
            made.append(Doc(
                id=f"mail-{key}-{n}", path=f"mail/{owner}/{key}-{n}.eml", source="mail", kind="email", title=title,
                created=created, acl_users=[owner],
                sections=[(None, [f"Hi {first(owner)},", body, f"Best, {first(sender)}"])],
                meta=mail_meta(sender, [owner], created, f"{key}-{n}")))
        return made[0], made[1]

    def meeting_day(r: random.Random) -> str:
        return fmt_date(date(2027, 3, 1) + timedelta(days=r.randint(0, 60)))

    old, new = values.pair(meeting_day)
    venue = values.one(lambda r: r.choice(VENUES))
    owner = rng.choice(PARTNERS)
    older, newer = mails("lp-annual-meeting", "ruth", owner,
                         ("LP annual meeting: save the date", "LP annual meeting: new date"),
                         (f"the annual meeting with our LPs is on {old}, at {venue}. Please keep the day free.",
                          f"the annual meeting with our LPs has moved to {new}. The place stays {venue}."),
                         (date(2026, 9, 14), date(2026, 11, 3)))
    add(older, newer, owner, "When is the annual meeting with our LPs?", new, old)

    old, new = values.pair(lambda r: r.choice(VENUES))
    owner = rng.choice(ANALYSTS)
    older, newer = mails("team-offsite", "nadia", owner, ("Team offsite: the venue", "Team offsite: new venue"),
                         (f"the team offsite on 22 January 2027 is at {old}. Travel details follow.",
                          f"the team offsite moves to {new}. The date stays 22 January 2027."),
                         (date(2026, 8, 20), date(2026, 10, 28)))
    add(older, newer, owner, "Where is the team offsite?", new, old)

    return Part(docs=docs, questions=questions)
