"""Long documents of the LARGE corpus: six families, about 2,000 to 6,000 tokens each (decision 0011).

The five long documents of the main corpus share one template each. Here that is not enough: with ~150 long
documents, one template per kind would make chunking and reranking show nothing. So:

    - Six families with their own sections and their own facts: investment committee memos, quarterly
      portfolio reviews, policies (six kinds), committee meeting transcripts, technical due diligence
      reports, LP side letters.
    - Each section mixes sentences made from the words of ITS topic (many openers and predicates, so few
      sentences repeat) with the section's facts. The number of sentences per section is random, so a fact
      lands at the start, the middle or the end of a document.
    - Look-alikes on purpose: the same company in three quarters, the same policy in four years, side letters
      of different LPs with the same clauses, memos of companies in one sector.
    - Only the first section names the company, the quarter or the year. Later sections say "the Company",
      "this policy", "this quarter", as real documents do.

A Fact is one sentence with a short answer (`must`) in it. The generator keeps a fact for a question only
if `must` is in the document exactly once, so "the chunk with the answer" is never ambiguous.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .world import FUND


@dataclass(frozen=True)
class Fact:
    sentence: str
    must: str  # the short answer; it is in `sentence`
    question: str  # "{doc}" stands for the words that name the document


@dataclass
class Long:
    """A long document before it becomes a Doc: sections (heading, paragraphs) and its facts by section."""
    sections: list[tuple[str | None, list[str]]]
    facts: list[tuple[str, Fact]] = field(default_factory=list)  # (section heading, fact)
    cues: list[tuple[str, str]] = field(default_factory=list)  # transcripts only: (speaker, line)


# ---------------------------------------------------------------- sentences from the words of a topic

OPENERS = ("", "", "", "", "In short, ", "As noted earlier, ", "On balance, ", "For now, ", "Over the period, ",
           "In practice, ", "Again, ", "By contrast, ", "At the same time, ", "Looking ahead, ", "So far, ",
           "To be clear, ", "In our view, ", "Put simply, ")
PREDICATES = (
    "looks stable when we compare it with the plan",
    "was discussed in two separate working sessions",
    "needs more work before the next review",
    "is better documented than at most companies of this size",
    "depends on a small number of people",
    "was checked against the figures in the data room",
    "moved in the right direction during the period",
    "is still a matter of judgement rather than data",
    "follows the same pattern as in similar cases we know",
    "has no open questions at this point",
    "was raised by more than one person in the interviews",
    "is described in more detail in the appendix",
    "will be reviewed again in six months",
    "is in line with what the market expects",
    "came out weaker than the first estimate",
    "came out stronger than the first estimate",
    "is easy to explain to a new reader",
    "has changed little since the last update",
    "is monitored every month by the finance team",
    "was confirmed in writing after the meeting",
    "is a common source of delay in projects like this",
    "is not unusual for this stage",
    "should be read together with the section on risks",
    "drew questions from the outside adviser",
    "rests on assumptions that we tested twice",
    "is one of the clearer parts of the picture",
    "remains the main open point for the team",
    "was simplified after feedback from the reviewers",
    "fits the long-term plan that was agreed earlier",
    "is handled by a named owner with a clear deadline",
)
NUMBERED = (
    "{noun} was reviewed in {a} separate sessions over {b} weeks",
    "the team spent about {a} working days on {noun}",
    "{noun} is tracked against {a} internal measures",
    "{noun} came up in {a} of the {b} interviews",
    "{noun} has been on the agenda {a} times since the start of the year",
    "about {a} pages of the appendix deal with {noun}",
    "the first draft on {noun} was rewritten {a} times",
)


def _cap(text: str) -> str:
    return text[0].upper() + text[1:]


def prose(rng: random.Random, nouns: tuple[str, ...], n: int, who: str) -> list[str]:
    """n sentences about the topic. `who` replaces {who}: "the Company", "this policy", "the fund"."""
    out = []
    for _ in range(n):
        noun = rng.choice(nouns).format(who=who)
        if rng.random() < 0.8:
            out.append(_cap(f"{rng.choice(OPENERS)}{noun} {rng.choice(PREDICATES)}."))
        else:
            out.append(_cap(rng.choice(NUMBERED).format(noun=noun, a=rng.randint(2, 9), b=rng.randint(10, 19)) + "."))
    return out


def paragraphs(rng: random.Random, sentences: list[str], facts: list[str]) -> list[str]:
    """Put each fact at a random place among the sentences, then group them into paragraphs of 3 to 6."""
    body = list(sentences)
    for fact in facts:
        body.insert(rng.randint(0, len(body)), fact)
    out = []
    while body:
        take = rng.randint(3, 6)
        out.append(" ".join(body[:take]))
        body = body[take:]
    return out


Section = tuple[str, tuple[str, ...], list[Fact]]  # heading, topic nouns, facts


def assemble(rng: random.Random, plan: list[Section], target_tokens: int, who: str, keep_first: int = 0) -> Long:
    """Spread about target_tokens over the sections (random weights), about 15 tokens per sentence
    (measured with the model's tokenizer: a sentence plus its share of the paragraph).
    The first `keep_first` sections stay short: the title block names the document there."""
    weights = [rng.uniform(0.4, 1.8) for _ in plan]
    total = target_tokens / 15
    long = Long([])
    for n, (heading, nouns, facts) in enumerate(plan):
        count = 2 if n < keep_first else max(3, round(total * weights[n] / sum(weights)))
        long.sections.append((heading, paragraphs(rng, prose(rng, nouns, count, who), [f.sentence for f in facts])))
        long.facts += [(heading, f) for f in facts]
    return long


# ---------------------------------------------------------------- 1. investment committee memos (docx)

def memo(rng: random.Random, c: dict, target: int) -> Long:
    name, r = c["name"], rng.randint
    rival = rng.choice(("Northgate", "Brightwell", "Calloway", "Densmore", "Everline", "Foxley", "Greystone"))
    month = rng.choice(("January", "March", "April", "June", "August", "September", "November"))
    plan: list[Section] = [
        ("1. Executive summary", ("the round", "the investment case", "the timing of the round"), [
            Fact(f"{FUND} proposes to lead the {c['round']} round of {name}, a {c['sector']} company based in "
                 f"{c['city']}.", c["round"], ""),
            Fact(f"{name} asks for USD {c['raise']} million of new money in this round.",
                 f"USD {c['raise']} million of new money", "How much new money does {doc} say the company asks for?"),
        ]),
        ("2. Market", ("the market", "the serviceable market", "demand in {who}'s segment", "market growth"), [
            Fact(f"The deal team estimates the serviceable market at USD {r(11, 49) / 10} billion.",
                 "", ""),
        ]),
        ("3. Product", ("the product", "the product roadmap", "the release process", "the user interface"), [
            Fact(f"The product needs on average {r(3, 15)} weeks to go live at a new customer.",
                 "", ""),
        ]),
        ("4. Customers", ("the customer base", "customer concentration", "the renewal pattern", "customer feedback"), [
            Fact(f"The largest customer accounts for {r(8, 31)} percent of revenue.",
                 "", "What share of revenue comes from the largest customer, according to {doc}?"),
            Fact(f"The Company serves {r(40, 900)} paying customers today.", "", "How many paying customers does {doc} report?"),
        ]),
        ("5. Unit economics", ("unit economics", "the cost to serve", "pricing", "sales efficiency"), [
            Fact(f"Gross margin was {r(41, 84)} percent last year.", "", "What gross margin did the company have last year, according to {doc}?"),
            Fact(f"The payback period on sales and marketing cost is {r(9, 30)} months.", "",
                 "What payback period on sales and marketing cost does {doc} give?"),
            Fact(f"Net revenue retention stood at {r(96, 139)} percent.", "", "What net revenue retention does {doc} report?"),
        ]),
        ("6. Competition", ("the competition", "{who}'s position against rivals", "switching costs", "price pressure"), [
            Fact(f"The closest rival is {rival}, which sells mainly to larger companies.", f"The closest rival is {rival}",
                 "Which company does {doc} name as the closest rival?"),
        ]),
        ("7. Team", ("the team", "the founders", "hiring", "the management bench"), [
            Fact(f"The Company has {c['heads']} employees, of whom {r(20, 70)} percent work in engineering.",
                 f"{c['heads']} employees", "How many employees does {doc} report?"),
            Fact(f"The founders started the Company in {r(2012, 2022)}.", "", "In what year was the company founded, according to {doc}?"),
        ]),
        ("8. Financial plan", ("the financial plan", "the revenue forecast", "the cost base", "cash use"), [
            Fact(f"The plan shows revenue of USD {r(12, 95)} million in 2029.", "", "What revenue does the plan in {doc} show for 2029?"),
        ]),
        ("9. Use of proceeds", ("the use of the new money", "the hiring budget", "the research budget"), [
            Fact(f"About {r(30, 65)} percent of the new money goes to research and development.", "",
                 "What share of the new money goes to research and development, according to {doc}?"),
        ]),
        ("10. Price and terms", ("the price and terms", "the valuation", "the shareholder agreement"), [
            Fact(f"The proposed price values the Company at USD {c['pre']} million before the new money.",
                 f"USD {c['pre']} million before the new money", "What pre-money valuation does {doc} propose?"),
            Fact(f"The new shares carry a {rng.choice(('1x', '1.5x', '2x'))} {rng.choice(('non-participating', 'participating'))} "
                 "liquidation preference.", "", "What liquidation preference do the new shares carry, according to {doc}?"),
            Fact(f"The option pool is set at {r(8, 18)} percent after the round.", "",
                 "How big is the option pool after the round, according to {doc}?"),
        ]),
        ("11. Main risks", ("the main risks", "execution risk", "key person risk", "regulatory change"), [
            Fact(f"The Company has cash for {r(9, 30)} months at the current burn.", "",
                 "How many months of cash does the company have at the current burn, according to {doc}?"),
        ]),
        ("12. Diligence findings", ("the diligence work", "the reference calls", "the legal review", "the data room"), [
            Fact(f"We held reference calls with {r(4, 15)} customers.", "", "With how many customers were reference calls held, according to {doc}?"),
            Fact(f"One item is open: the main hosting contract ends in {month} and is not yet renewed.",
                 f"ends in {month}", "When does the main hosting contract end, according to {doc}?"),
        ]),
        ("13. Board and governance", ("governance", "the board", "information rights", "reporting"), [
            Fact(f"After closing, the fund takes {c['seats']} of the {c['board']} seats on the board.",
                 f"{c['seats']} of the {c['board']} seats", "How many board seats does the fund take after closing, according to {doc}?"),
        ]),
        ("14. Exit routes", ("exit routes", "possible buyers", "the holding period"), [
            Fact(f"The base case is a sale in year {(y := r(4, 8))} at {(x := r(3, 9))} times the money invested.",
                 f"a sale in year {y} at {x} times", "What base case for the exit does {doc} describe?"),
        ]),
        ("15. Recommendation", ("the recommendation", "the conditions", "next steps"), [
            Fact(f"The deal team recommends that the committee approve the round, subject to "
                 f"{(cond := rng.choice(CONDITIONS))}.", cond, "What condition does the recommendation in {doc} set?"),
        ]),
    ]
    return assemble(rng, _auto_must(plan), target, "the Company", keep_first=0)


CONDITIONS = ("a signed renewal of the main hosting contract", "a key person clause for the founders",
              "a clean report from the security audit", "the hiring of a chief financial officer",
              "a second outside investor taking part", "a final check of the customer contracts")


def _auto_must(plan: list[Section]) -> list[Section]:
    """A fact with an empty `must` takes the part of its sentence from the first digit on, without the
    final full stop, e.g. 'Gross margin was 58 percent last year.' -> '58 percent last year'. A fact with
    no question is context only (it is never asked about)."""
    out = []
    for heading, nouns, facts in plan:
        fixed = []
        for f in facts:
            must = f.must
            if not must and f.question:
                must = _from_number(f.sentence)
            fixed.append(Fact(f.sentence, must, f.question))
        out.append((heading, nouns, fixed))
    return out


def _from_number(sentence: str) -> str:
    """'The plan shows revenue of USD 41 million in 2029.' -> 'USD 41 million in 2029'.
    It starts one word early when that word is 'USD', and stops at a comma or the full stop."""
    words = sentence.rstrip(".").split(" ")
    start = next(i for i, w in enumerate(words) if any(ch.isdigit() for ch in w))
    if start and words[start - 1] == "USD":
        start -= 1
    return " ".join(words[start:]).split(", ")[0]


# ---------------------------------------------------------------- 2. quarterly portfolio reviews (docx)

def review(rng: random.Random, c: dict, year: int, quarter: int, target: int) -> Long:
    r = rng.randint
    product = rng.choice(("Atlas", "Beacon", "Cascade", "Delta", "Ember", "Fjord", "Granite", "Harbor"))
    plan: list[Section] = [
        ("1. Highlights", ("the quarter", "the main events"), [
            Fact(f"This review covers {c['name']} for Q{quarter} {year}.", "", ""),
        ]),
        ("2. Revenue", ("revenue", "the revenue mix", "pricing changes", "the order book"), [
            Fact(f"Annual recurring revenue reached USD {r(20, 400) / 10} million at the end of the quarter.", "",
                 "What annual recurring revenue did the company reach at the end of the quarter, according to {doc}?"),
        ]),
        ("3. Margins and costs", ("margins", "the cost base", "hosting costs", "supplier prices"), [
            Fact(f"Gross margin for the quarter was {r(40, 82)} percent.", "", "What gross margin does {doc} report for the quarter?"),
        ]),
        ("4. Cash and runway", ("cash", "the burn rate", "working capital", "the bank facility"), [
            Fact(f"Net burn was USD {r(2, 40) / 10} million per month.", "", "What monthly net burn does {doc} report?"),
            Fact(f"At this burn the Company has {r(6, 36)} months of runway.", "", "How many months of runway does {doc} report?"),
        ]),
        ("5. Customers", ("customers", "churn", "the largest accounts", "customer support"), [
            Fact(f"The Company lost {r(1, 14)} customers during the quarter.", "", "How many customers did the company lose during the quarter, according to {doc}?"),
        ]),
        ("6. Sales pipeline", ("the sales pipeline", "new deals", "the sales team", "partner channels"), [
            Fact(f"The qualified pipeline stands at USD {r(15, 250) / 10} million.", "", "How big is the qualified pipeline, according to {doc}?"),
        ]),
        ("7. Product", ("the product", "releases", "the roadmap", "quality"), [
            Fact(f"The {product} release shipped {r(2, 11)} weeks later than planned.", f"The {product} release",
                 "Which release shipped later than planned, according to {doc}?"),
        ]),
        ("8. People", ("the team", "hiring", "attrition", "the culture survey"), [
            Fact(f"Headcount at the end of the quarter was {r(25, 420)} people.", "", "What headcount does {doc} report at the end of the quarter?"),
        ]),
        ("9. Risks", ("risks", "open issues", "the watch list"), []),
        ("10. Requests to the board", ("the requests to the board", "decisions needed"), [
            Fact(f"Management asks the board to {rng.choice(BOARD_ASKS)}.", "", ""),
        ]),
    ]
    plan = _auto_must(plan)
    # the board ask is a question too: its `must` is the ask itself
    ask = plan[-1][2][0]
    plan[-1] = (plan[-1][0], plan[-1][1], [Fact(ask.sentence, ask.sentence.split("board to ")[1].rstrip("."),
                                                "What does management ask the board to approve in {doc}?")])
    return assemble(rng, plan, target, "the Company", keep_first=1)


BOARD_ASKS = ("approve a sales office in Madrid", "approve a bridge loan from existing investors",
              "approve a larger option pool", "approve the purchase of a small rival", "approve a new price list",
              "approve the move to a single cloud provider", "approve a second product line",
              "approve a debt facility with a bank")


# ---------------------------------------------------------------- 3. policies (pdf), six kinds, by year

POLICY_KINDS = {
    "it-security": ("IT security policy", [
        ("Passwords", ("passwords", "password managers", "shared accounts"),
         ["Passwords must have at least {n} characters.", (10, 16)], "How many characters must a password have under {doc}?"),
        ("Devices", ("laptops", "phones", "lost devices"),
         ["A laptop locks itself after {n} minutes without use.", (3, 15)], "After how many minutes does a laptop lock itself under {doc}?"),
        ("Training", ("security training", "phishing tests", "new joiners"),
         ["Security training is repeated every {n} months.", (6, 24)], "How often is security training repeated under {doc}?"),
        ("Incidents", ("incident reports", "the response team", "lessons learned"),
         ["A suspected breach is reported within {n} hours.", (1, 24)], "Within how many hours must a suspected breach be reported under {doc}?"),
        ("Access", ("access rights", "access reviews", "leavers"),
         ["Access rights are reviewed every {n} days.", (30, 180)], "How often are access rights reviewed under {doc}?"),
    ]),
    "data-retention": ("data retention policy", [
        ("Deal records", ("deal records", "data rooms", "closed deals"),
         ["Deal records are kept for {n} years after exit.", (5, 12)], "How long are deal records kept after exit under {doc}?"),
        ("Email", ("email archives", "mailboxes of leavers"),
         ["Mailboxes of leavers are deleted after {n} months.", (3, 24)], "After how many months are mailboxes of leavers deleted under {doc}?"),
        ("Personal data", ("personal data", "candidate files", "consent records"),
         ["Candidate files are deleted after {n} months.", (6, 36)], "After how many months are candidate files deleted under {doc}?"),
        ("Backups", ("backups", "restore tests"),
         ["Backups are kept for {n} days.", (30, 400)], "For how many days are backups kept under {doc}?"),
        ("Legal holds", ("legal holds", "requests from regulators"),
         ["A legal hold is confirmed within {n} business days.", (1, 10)], "Within how many business days is a legal hold confirmed under {doc}?"),
    ]),
    "procurement": ("procurement policy", [
        ("Quotes", ("quotes", "supplier selection"),
         ["Purchases above USD {n},000 need three written quotes.", (5, 60)], "Above what amount do purchases need three written quotes under {doc}?"),
        ("Contracts", ("contracts", "contract terms", "renewals"),
         ["Contracts longer than {n} months need legal review.", (6, 36)], "Contracts longer than how many months need legal review under {doc}?"),
        ("Payment terms", ("payment terms", "invoices"),
         ["Invoices are paid within {n} days.", (14, 60)], "Within how many days are invoices paid under {doc}?"),
        ("Supplier checks", ("supplier checks", "sanctions screening"),
         ["New suppliers are screened every {n} months.", (6, 24)], "How often are new suppliers screened under {doc}?"),
        ("Approvals", ("approvals", "spending limits"),
         ["Spending above USD {n},000 needs approval from a partner.", (20, 150)], "Above what amount does spending need approval from a partner under {doc}?"),
    ]),
    "remote-work": ("remote work policy", [
        ("Working abroad", ("working abroad", "tax rules"),
         ["Staff may work from abroad for up to {n} days a year.", (10, 60)], "For how many days a year may staff work from abroad under {doc}?"),
        ("Office days", ("office days", "team days"),
         ["Staff spend at least {n} days a week in the office.", (1, 4)], "How many days a week do staff spend in the office under {doc}?"),
        ("Equipment", ("home equipment", "the equipment budget"),
         ["The home office budget is USD {n} per year.", (300, 1500)], "What is the home office budget per year under {doc}?"),
        ("Core hours", ("core hours", "meetings across time zones"),
         ["Core hours end at {n} in the afternoon.", (2, 5)], "When do core hours end under {doc}?"),
        ("Security at home", ("security at home", "home networks"),
         ["Home routers are updated every {n} months.", (3, 12)], "How often are home routers updated under {doc}?"),
    ]),
    "conflicts": ("conflicts of interest policy", [
        ("Gifts", ("gifts", "hospitality"),
         ["Gifts above USD {n} are reported to compliance.", (50, 400)], "Above what value are gifts reported under {doc}?"),
        ("Outside roles", ("outside roles", "board seats outside the firm"),
         ["Staff may hold at most {n} outside board seats.", (1, 4)], "How many outside board seats may staff hold under {doc}?"),
        ("Personal trading", ("personal trading", "the restricted list"),
         ["A personal trade is pre-cleared {n} business days ahead.", (1, 5)], "How many business days ahead is a personal trade pre-cleared under {doc}?"),
        ("Family links", ("family links", "related parties"),
         ["Family links are declared within {n} days of joining.", (10, 60)], "Within how many days of joining are family links declared under {doc}?"),
        ("Records", ("the conflicts register", "annual returns"),
         ["The conflicts register is checked every {n} months.", (3, 12)], "How often is the conflicts register checked under {doc}?"),
    ]),
    "travel": ("travel policy", [
        ("Air travel", ("air travel", "flight bookings"),
         ["Business class is allowed for flights longer than {n} hours.", (5, 10)], "For flights longer than how many hours is business class allowed under {doc}?"),
        ("Hotels", ("hotels", "hotel bookings"),
         ["The hotel limit is USD {n} per night in capital cities.", (180, 380)], "What is the hotel limit per night in capital cities under {doc}?"),
        ("Rail", ("rail travel", "ground transport"),
         ["Rail is the first choice for journeys shorter than {n} hours.", (2, 6)], "For journeys shorter than how many hours is rail the first choice under {doc}?"),
        ("Meals", ("meals while travelling", "the meal allowance"),
         ["The daily meal allowance abroad is USD {n}.", (50, 110)], "What is the daily meal allowance abroad under {doc}?"),
        ("Claims", ("expense claims", "receipts"),
         ["Expense claims are filed within {n} days of the trip.", (14, 90)], "Within how many days of the trip are expense claims filed under {doc}?"),
    ]),
}
POLICY_COMMON = (
    ("Purpose", ("the purpose of {who}", "the rules in {who}")),
    ("Scope", ("the scope of {who}", "who {who} covers", "contractors")),
    ("Roles", ("the role of managers", "the role of the compliance team", "the policy owner")),
    ("Breaches", ("breaches of {who}", "disciplinary steps", "reporting a breach")),
    ("Review", ("the yearly review of {who}", "changes to {who}", "questions about {who}")),
)


def policy(rng: random.Random, kind: str, year: int, target: int) -> Long:
    label, specific = POLICY_KINDS[kind]
    plan: list[Section] = [(f"1. {POLICY_COMMON[0][0]}", POLICY_COMMON[0][1], [
        Fact(f"This is the {year} {label} of {FUND}. It replaces all earlier versions.", "", "")])]
    plan.append((f"2. {POLICY_COMMON[1][0]}", POLICY_COMMON[1][1], []))
    plan.append((f"3. {POLICY_COMMON[2][0]}", POLICY_COMMON[2][1], []))
    for n, (heading, nouns, (sentence, (lo, hi)), question) in enumerate(specific, start=4):
        value = rng.randint(lo, hi)
        text = sentence.format(n=value)
        plan.append((f"{n}. {heading}", nouns, [Fact(text, "", question)]))
    plan.append((f"{len(plan) + 1}. {POLICY_COMMON[3][0]}", POLICY_COMMON[3][1], []))
    plan.append((f"{len(plan) + 1}. {POLICY_COMMON[4][0]}", POLICY_COMMON[4][1], []))
    return assemble(rng, _auto_must(plan), target, "this policy", keep_first=1)


# ---------------------------------------------------------------- 4. committee meeting transcripts (vtt)

TALK = (
    "Let me add one point on {noun}.",
    "Agreed, and the figures on {noun} support it.",
    "Can we write down the open questions on {noun} before we move on?",
    "The paper on {noun} is clear, and I read it twice.",
    "We should compare {noun} with what we saw in the last three deals.",
    "At this stage, {noun} is not a worry for me.",
    "Let us keep {noun} on the list for the next meeting.",
    "I am not sure about {noun} yet, to be honest.",
    "Who owns {noun} after today?",
    "I spoke to the founders about {noun} last week.",
    "That matches my notes on {noun}.",
    "Good point. {noun_cap} was also raised by the auditors.",
    "Can someone send me the latest numbers on {noun}?",
    "My worry is still {noun}.",
    "We spent a lot of time on {noun} in the summer.",
)


def meeting(rng: random.Random, people: list[str], companies: list[dict], target: int) -> Long:
    """Five agenda items. A company is named once, when its item opens; later turns say "they"."""
    r = rng.randint
    items = []
    for order, c in zip(("first", "second"), companies[:2]):
        items.append((f"the {c['name']} round", ("the round", "their numbers", "the price", "their team", "the terms"), [
            Fact(f"The {order} item is {c['name']}, the {c['round']} round we have looked at for a while.", "", ""),
            Fact(f"We approve them at a pre-money valuation of USD {r(20, 180)} million.", "",
                 f"At {{doc}}, at what pre-money valuation was {c['name']} approved?"),
            Fact(f"For them the condition is {rng.choice(CONDITIONS)}.", "", ""),
        ]))
    watch = companies[2]
    items.append((f"the watch list", ("the watch list", "their runway", "the bridge", "their burn"), [
        Fact(f"Next is the watch list. {watch['name']} is the company that worries me most.", "", ""),
        Fact(f"They have {r(4, 11)} months of cash left at the current burn.", "",
             f"At {{doc}}, how many months of cash did {watch['name']} have left?"),
    ]))
    items.append(("the fund reserves", ("the reserves", "follow-on rounds", "the fund model"), [
        Fact("On reserves: the fund made more follow-on rounds than the model planned.", "", ""),
        Fact(f"Then we agree to cap the follow-on reserve at {r(20, 45)} percent of the fund.", "",
             "At {doc}, what cap on the follow-on reserve was agreed?"),
    ]))
    items.append(("hiring", ("hiring", "the analyst team", "the recruiting firm"), [
        Fact("Last item is hiring for next year.", "", ""),
        Fact(f"We open {r(2, 6)} analyst roles in the first quarter.", "", "At {doc}, how many analyst roles were opened?"),
    ]))
    turns_total = target // 19
    per_item = turns_total // len(items)
    cues: list[tuple[str, str]] = [(people[0], "Good morning. We have five items today, so let us start.")]
    facts: list[tuple[str, Fact]] = []
    for topic, nouns, item_facts in _auto_must_items(items):
        talk = []
        for _ in range(max(6, per_item + r(-per_item // 3, per_item // 3))):
            noun = rng.choice(nouns)
            talk.append((rng.choice(people), rng.choice(TALK).format(noun=noun, noun_cap=_cap(noun))))
        opening, rest = item_facts[0], item_facts[1:]
        body = list(talk)
        for f in rest:
            body.insert(rng.randint(2, len(body)), (rng.choice(people), f.sentence))
        cues += [(rng.choice(people[:3]), opening.sentence)] + body
        facts += [(topic, f) for f in rest if f.question]
    cues.append((people[0], "Thank you all. The minutes will follow."))
    return Long([(None, [f"{who}: {line}" for who, line in cues])], facts, cues)


def _auto_must_items(items):
    return [(topic, nouns, facts) for topic, nouns, facts in _auto_must(items)]


# ---------------------------------------------------------------- 5. technical due diligence reports (docx)

def diligence(rng: random.Random, c: dict, target: int) -> Long:
    r = rng.randint
    cloud = rng.choice(("a single cloud region", "two cloud regions", "a private data center", "three cloud regions"))
    plan: list[Section] = [
        ("1. Scope", ("the scope of the review", "the review team", "the method"), [
            Fact(f"This report covers the technical due diligence of {c['name']} for {FUND}.", "", ""),
        ]),
        ("2. Architecture", ("the architecture", "the main services", "the data model", "integration points"), [
            Fact(f"The platform runs in {cloud}.", "", ""),
            Fact(f"The system is split into {r(4, 40)} services.", "", "Into how many services is the system split, according to {doc}?"),
        ]),
        ("3. Reliability", ("reliability", "outages", "on-call duty", "monitoring"), [
            Fact(f"Measured uptime over the last year was {r(990, 999) / 10} percent.", "",
                 "What uptime over the last year does {doc} report?"),
        ]),
        ("4. Security", ("security", "penetration tests", "secrets handling", "patching"), [
            Fact(f"The last penetration test found {r(0, 6)} critical issues.", "",
                 "How many critical issues did the last penetration test find, according to {doc}?"),
        ]),
        ("5. Code quality", ("code quality", "the test suite", "code reviews", "technical debt"), [
            Fact(f"Automated tests cover {r(35, 88)} percent of the code.", "", "What share of the code do automated tests cover, according to {doc}?"),
        ]),
        ("6. Data protection", ("data protection", "personal data", "encryption", "data location"), [
            Fact(f"Customer data is deleted {r(30, 180)} days after a contract ends.", "",
                 "How many days after a contract ends is customer data deleted, according to {doc}?"),
        ]),
        ("7. Infrastructure cost", ("infrastructure cost", "the cloud bill", "cost controls"), [
            Fact(f"The cloud bill is USD {r(20, 400)} thousand per month.", "", "What is the monthly cloud bill, according to {doc}?"),
        ]),
        ("8. Open source", ("open source use", "licences", "the dependency list"), [
            Fact(f"The review found {r(1, 30)} components under a copyleft licence.", "",
                 "How many components under a copyleft licence did the review find, according to {doc}?"),
        ]),
        ("9. Team practices", ("team practices", "the release cadence", "documentation"), [
            Fact(f"The team ships to production about {r(2, 40)} times a week.", "",
                 "How often does the team ship to production, according to {doc}?"),
        ]),
        ("10. Scalability", ("scalability", "load tests", "the database"), [
            Fact(f"Load tests reached {r(2, 20)} times the current peak traffic.", "",
                 "How far did load tests go above the current peak traffic, according to {doc}?"),
        ]),
        ("11. Findings and remediation", ("the findings", "the remediation plan", "owners and deadlines"), [
            Fact(f"The remediation plan needs about {r(2, 9)} engineer-months of work.", "",
                 "How much work does the remediation plan need, according to {doc}?"),
        ]),
    ]
    return assemble(rng, _auto_must(plan), target, "the Company", keep_first=1)


# ---------------------------------------------------------------- 6. LP side letters (docx)

def side_letter(rng: random.Random, lp: str, target: int) -> Long:
    r = rng.randint
    plan: list[Section] = [
        ("1. Parties", ("the parties", "the fund documents"), [
            Fact(f"This side letter is made between {FUND} Fund IV and {lp}.", "", ""),
        ]),
        ("2. Management fee", ("the management fee", "fee offsets", "the fee base"), [
            Fact(f"The Investor pays a management fee of {r(12, 20) / 10} percent a year.", "",
                 "What management fee does the investor pay under {doc}?"),
        ]),
        ("3. Most favoured nation", ("the most favoured nation right", "terms given to other investors"), [
            Fact(f"The most favoured nation right covers investors with commitments of at least USD {r(10, 80)} million.", "",
                 "Which commitments does the most favoured nation right cover under {doc}?"),
        ]),
        ("4. Reporting", ("reporting", "quarterly reports", "the annual meeting"), [
            Fact(f"Quarterly reports reach the Investor within {r(30, 75)} days of quarter end.", "",
                 "Within how many days of quarter end do quarterly reports reach the investor under {doc}?"),
        ]),
        ("5. Co-investment", ("co-investment rights", "allocation of co-investments"), [
            Fact(f"The Investor may co-invest up to USD {r(2, 25)} million per deal.", "",
                 "How much may the investor co-invest per deal under {doc}?"),
        ]),
        ("6. Excluded sectors", ("excluded sectors", "the exclusion list", "opt-out rights"), [
            Fact(f"The Investor may opt out of deals in {rng.choice(EXCLUDED)}.", "", ""),
        ]),
        ("7. Transfers", ("transfers of the interest", "consent to transfer", "affiliates"), [
            Fact(f"A transfer to an affiliate needs {r(10, 45)} days of notice.", "",
                 "How many days of notice does a transfer to an affiliate need under {doc}?"),
        ]),
        ("8. Key persons", ("the key person clause", "the investment period"), [
            Fact(f"A key person event suspends new investments for {r(60, 180)} days.", "",
                 "For how many days does a key person event suspend new investments under {doc}?"),
        ]),
        ("9. Confidentiality", ("confidentiality", "public records requests"), [
            Fact(f"The Investor keeps fund information confidential for {r(2, 7)} years.", "",
                 "For how many years does the investor keep fund information confidential under {doc}?"),
        ]),
        ("10. Notices", ("notices", "addresses for notices", "governing law"), []),
    ]
    plan = _auto_must(plan)
    sector = plan[5][2][0]
    plan[5] = (plan[5][0], plan[5][1], [Fact(sector.sentence, sector.sentence.split("deals in ")[1].rstrip("."),
                                             "Which deals may the investor opt out of under {doc}?")])
    return assemble(rng, plan, target, "the Investor", keep_first=1)


EXCLUDED = ("defence and weapons", "tobacco", "gambling", "coal mining", "oil and gas exploration", "adult content")
