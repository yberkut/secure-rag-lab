"""Five long documents (3,000 to 6,000 tokens each) with real structure, and the golden questions about them.

Why they exist: every other document is short (median about 95 tokens). At a chunk size of 510 tokens
almost every document is one chunk, so chunking, context and neighbour expansion cannot show anything.

The traps are on purpose:
    - Two documents of the same kind share one template: two investment committee memos (Talvik Robotics,
      Brisen Analytics) and two travel policies (2024, 2026). Only the numbers differ.
    - A chunk in the middle does not name its document. It says "the Company" or "this policy".
      So a chunk with "Gross margin was 58 percent last year." could belong to either memo.
    - Boilerplate sentences repeat in every section, as in real policies and memos.

No random numbers here: the text is fixed, so the old documents and the old golden set stay the same.
Words that the older golden questions use (client dinner, paid time off, pre-money valuation, ...) are kept
out on purpose, so these documents do not steal the answers of the older questions.
"""

from __future__ import annotations

from datetime import date

from .world import FUND

# ---------------------------------------------------------------- investment committee memos (docx)

MEMO_FILLER = (
    "The deal team looked at {topic} in detail during the last six weeks.",
    "On {topic}, the Company compares well with the other companies we met this year.",
    "The figures on {topic} come from the Company's own data room and were checked by the deal team.",
    "We discussed {topic} with the management team twice, once in person and once by video.",
    "The Company shared monthly figures on {topic} for the last three years.",
    "For {topic}, we used the same method as in our earlier committee papers.",
    "The management team was open about {topic} and answered every question in writing.",
    "We think that {topic} supports the case for this round.",
    "An outside adviser reviewed {topic} and found nothing that changes our position.",
    "The appendix in the data room holds the detailed tables on {topic}.",
    "We will track {topic} every quarter after closing and report it to the committee.",
    "Nothing we learned about {topic} conflicts with what the founders told us at the first meeting.",
    "The founders expect {topic} to improve as the product matures, and we share that expectation.",
    "Our sector notes from earlier years describe {topic} at similar companies, and the picture is close.",
)

MEMOS = {
    "talvik": {
        "name": "Talvik Robotics", "sector": "industrial software", "city": "Tampere", "round": "Series B",
        "raise": 24, "market": "mid-sized factories that run mixed production lines", "sam": 3.1,
        "top": 14, "gm": 58, "payback": 19, "heads": 132, "eng": 71, "founded": 2019, "rev28": 41,
        "pre": 96, "liq": "1.5x", "seats": 2, "board": 7, "hosting": "March", "refs": 9,
        "condition": "a signed renewal of the main hosting contract before closing",
    },
    "brisen": {
        "name": "Brisen Analytics", "sector": "logistics", "city": "Malmo", "round": "Series B",
        "raise": 18, "market": "freight forwarders with fewer than 500 employees", "sam": 2.4,
        "top": 22, "gm": 71, "payback": 14, "heads": 88, "eng": 39, "founded": 2020, "rev28": 33,
        "pre": 74, "liq": "1x", "seats": 1, "board": 5, "hosting": "June", "refs": 6,
        "condition": "a key person clause for the two founders",
    },
}


def memo_sections(f: dict) -> list[tuple[str, list[str]]]:
    """Thirteen numbered sections. Only section 1 names the company; the rest say "the Company"."""
    facts = [
        ("1. Executive summary", "the round", [
            (f"{FUND} proposes to lead the {f['round']} round of {f['name']}, a {f['sector']} company based in "
            f"{f['city']}."),
            f"{f['name']} asks for USD {f['raise']} million of new money in this round.",
        ]),
        ("2. Market", "the market", [
            f"The Company sells to {f['market']}.",
            f"The deal team estimates the serviceable market at USD {f['sam']} billion.",
        ]),
        ("3. Product", "the product", [
            "The product runs in the customer's own cloud account and needs no hardware on site.",
        ]),
        ("4. Customers", "the customer base", [
            f"The largest customer accounts for {f['top']} percent of revenue.",
        ]),
        ("5. Unit economics", "unit economics", [
            f"Gross margin was {f['gm']} percent last year.",
            f"The payback period on sales and marketing cost is {f['payback']} months.",
        ]),
        ("6. Competition", "the competition", [
            "Two larger vendors offer a similar product, but neither sells to companies of this size.",
        ]),
        ("7. Team", "the team", [
            f"The Company has {f['heads']} employees, of whom {f['eng']} work in engineering.",
            f"The two founders started the Company in {f['founded']}.",
        ]),
        ("8. Financial plan", "the financial plan", [
            f"The plan shows revenue of USD {f['rev28']} million in 2028.",
        ]),
        ("9. Price and terms", "the price and terms", [
            f"The proposed price values the Company at USD {f['pre']} million before the new money.",
            f"The new shares carry a {f['liq']} non-participating liquidation preference.",
        ]),
        ("10. Main risks", "the main risks", [
            "The sales cycle is long, and a slow quarter would use cash faster than planned.",
        ]),
        ("11. Diligence findings", "the diligence work", [
            f"We held reference calls with {f['refs']} customers; all of them would buy the product again.",
            f"One item is open: the main hosting contract ends in {f['hosting']} and is not yet renewed.",
        ]),
        ("12. Board and governance", "governance", [
            f"After closing, the fund takes {f['seats']} of the {f['board']} seats on the board.",
        ]),
        ("13. Recommendation", "the recommendation", [
            f"The deal team recommends that the committee approve the round, subject to {f['condition']}.",
        ]),
    ]
    return [(heading, _mix(own, topic, MEMO_FILLER, n)) for n, (heading, topic, own) in enumerate(facts)]


# ---------------------------------------------------------------- travel and expense policies (pdf)

POLICY_FILLER = (
    "This section covers {topic} for every employee and every office of the firm.",
    "The rules on {topic} apply to partners, staff and contractors in the same way.",
    "Where a local law sets a stricter rule on {topic}, the local law applies.",
    "Managers check that their teams follow the rules on {topic}.",
    "The finance team reviews the rules on {topic} once a year and may change them with one month of notice.",
    "A breach of the rules on {topic} is reported to the finance team and may lead to disciplinary steps.",
    "Questions about {topic} go to the finance team first, then to the chief financial officer.",
    "Booking records for {topic} are kept in the finance system for seven years.",
    "Exceptions on {topic} are approved in writing ahead of the trip, never afterwards.",
    "Staff choose the most economical option for {topic} that still fits the work.",
    "The rules on {topic} never come before personal safety, which always comes first.",
    "This policy does not cover {topic} for trips that a portfolio company pays for directly.",
    "New joiners read the part on {topic} in their first week, and their manager confirms it.",
    "The travel desk can explain {topic} before a trip if anything is unclear.",
)

POLICIES = {
    2024: {"advance": 14, "business": 6, "hotel": 260, "rail": 4, "meal_abroad": 70, "meal_home": 45,
           "km": "0.40", "conference": "1,500", "approve": "5,000", "claim": 60},
    2026: {"advance": 10, "business": 8, "hotel": 290, "rail": 3, "meal_abroad": 85, "meal_home": 55,
           "km": "0.45", "conference": "2,000", "approve": "6,000", "claim": 30},
}


def policy_sections(year: int, f: dict) -> list[tuple[str, list[str]]]:
    """Twelve numbered sections. Only section 1 names the year; the rest say "this policy"."""
    facts = [
        ("1. Purpose", "travel and expenses", [
            f"This is the {year} travel and expense policy of {FUND}. It replaces all earlier versions.",
        ]),
        ("2. Scope", "the scope of this policy", [
            "This policy applies to every trip made for the firm, inside and outside the home country.",
        ]),
        ("3. Booking travel", "booking travel", [
            f"All trips are booked through the travel desk at least {f['advance']} days before departure.",
        ]),
        ("4. Air travel", "air travel", [
            "Economy class is the rule for every flight.",
            f"Business class is allowed only for flights longer than {f['business']} hours.",
        ]),
        ("5. Hotels", "hotels", [
            f"The hotel limit is USD {f['hotel']} per night in capital cities.",
        ]),
        ("6. Ground transport", "ground transport", [
            f"Rail is the first choice for any journey shorter than {f['rail']} hours.",
        ]),
        ("7. Meals while travelling", "meals while travelling", [
            (f"The daily meal allowance is USD {f['meal_abroad']} on trips abroad and USD {f['meal_home']} "
            "on trips at home."),
        ]),
        ("8. Private cars", "private cars", [
            f"Use of a private car for work is paid at USD {f['km']} per kilometre.",
        ]),
        ("9. Phones and data abroad", "phones and data abroad", [
            "Staff buy a local data package when a trip is longer than five days.",
        ]),
        ("10. Conferences and training", "conferences and training", [
            f"Conference fees above USD {f['conference']} need approval from a partner.",
        ]),
        ("11. Approvals", "approvals", [
            f"A trip with a total cost above USD {f['approve']} needs approval from the chief financial officer.",
        ]),
        ("12. Reimbursement", "reimbursement", [
            f"Expense claims must be submitted within {f['claim']} days of the end of the trip.",
        ]),
    ]
    return [(heading, _mix(own, topic, POLICY_FILLER, n)) for n, (heading, topic, own) in enumerate(facts)]


def _mix(own: list[str], topic: str, filler: tuple[str, ...], n: int) -> list[str]:
    """The section's own facts in the middle of fourteen boilerplate sentences, as in real documents."""
    boiler = [filler[(n + i) % len(filler)].format(topic=topic) for i in range(14)]
    return boiler[:6] + own + boiler[6:]


# ---------------------------------------------------------------- investment committee meeting (vtt)

MEETING_DATE = date(2026, 10, 14)
MEETING_ID = f"meeting-ic-{MEETING_DATE.isoformat()}"

MEETING_PEOPLE = ("mara", "tomas", "ingrid", "leo", "priya")

TALK_FILLER = (
    "Let me add one point on {topic}.",
    "Agreed, and the figures on {topic} support it.",
    "Can we write down the open questions on {topic} before we move on?",
    "The paper on {topic} is clear, and the team read it twice.",
    "We should compare {topic} with what we saw in the last three deals.",
    "At this stage, {topic} is not a worry.",
    "Let us keep {topic} on the list for the next meeting.",
    "The notes on {topic} will go out to everyone tomorrow.",
)


def meeting_turns(names: dict[str, str]) -> list[tuple[str, str]]:
    """Four agenda items. A company is named once at the start of its item; later turns say "they"."""
    mara, tomas, ingrid, leo, priya = (names[p] for p in MEETING_PEOPLE)
    items = [
        ("the agenda", [
            (mara, "Good morning. Today we have two new deals and one point on fund reserves."),
        ]),
        ("the Talvik Robotics round", [
            (tomas, "The first deal is Talvik Robotics, the Series B round we have looked at since the summer."),
            (ingrid, "They still have not renewed the hosting contract, so that stays a condition."),
        ]),
        ("the Brisen Analytics round", [
            (ingrid, "The second deal is Brisen Analytics, the freight software company from Malmo."),
            (mara, "Priya, please run the reference calls for them with the three largest customers."),
        ]),
        ("the fund reserves", [
            (tomas, "On reserves: the fund has made more follow-on rounds than the model planned."),
            (mara, "Then we agree to cap the follow-on reserve at 35 percent of the fund."),
        ]),
    ]
    speakers = [mara, tomas, ingrid, leo, priya]
    turns: list[tuple[str, str]] = []
    for n, (topic, own) in enumerate(items):
        talk = [(speakers[(n + i) % 5], TALK_FILLER[(n + i) % len(TALK_FILLER)].format(topic=topic))
                for i in range(40)]
        turns += talk[:2] + own[:1] + talk[2:20] + own[1:] + talk[20:]
    return turns + [(mara, "Thank you all. The minutes will follow.")]


# ---------------------------------------------------------------- the golden questions about them

def long_golden() -> list[dict]:
    """Questions whose answer sits in the middle of a long document. `section` names where it is."""
    t, b = MEMOS["talvik"], MEMOS["brisen"]
    p24, p26 = POLICIES[2024], POLICIES[2026]
    return [
        _long("L01", "leo", "What gross margin did Talvik Robotics have last year?",
              f"{t['gm']} percent", "ic-memo-talvik", "5. Unit economics"),
        _long("L02", "priya", "How many board seats does the fund take at Brisen Analytics after closing?",
              f"{b['seats']} of the {b['board']} seats", "ic-memo-brisen", "12. Board and governance"),
        _long("L03", "sam", "What liquidation preference do the new Talvik Robotics shares carry?",
              f"{t['liq']} non-participating", "ic-memo-talvik", "9. Price and terms"),
        _long("L04", "kim", "In the 2026 travel policy, what is the daily meal allowance on trips abroad?",
              f"USD {p26['meal_abroad']} on trips abroad", "travel-policy-2026", "7. Meals while travelling"),
        _long("L05", "dana", "Under the 2024 travel policy, business class is allowed for flights longer than how many hours?",
              f"{p24['business']} hours", "travel-policy-2024", "4. Air travel"),
        _long("L06", "owen", "Within how many days must expense claims be submitted under the 2026 travel policy?",
              f"{p26['claim']} days", "travel-policy-2026", "12. Reimbursement"),
        _long("L07", "leo", "At the October 2026 investment committee meeting, what cap on the follow-on reserve was agreed?",
              "35 percent of the fund", MEETING_ID, ""),
        _long("L08", "priya", "Who was asked to run the reference calls for Brisen Analytics at the October 2026 committee meeting?",
              "run the reference calls", MEETING_ID, "", answer="Priya Nair: she was asked to run the reference calls"),
    ]


def _long(id_: str, asker: str, question: str, must: str, source: str, section: str, answer: str = "") -> dict:
    """`must` is the short answer. It is in the document, so evaluate can find the chunk that holds it."""
    return {"id": id_, "type": "long", "asker": asker, "question": question, "expected_answer": answer or must,
            "must_contain": [must], "sources": [source], "requirement": "Q1, long document",
            "section": section}
