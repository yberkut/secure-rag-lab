"""The LARGE corpus: the whole world, with the main corpus as its exact slice (decision 0014).

Like test_golden.py, the checks read what the generators wrote (manifest.jsonl, people.json, companies.json,
the golden file), not their inner logic. The main corpus and its golden set have their own tests there.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from lab.datagen.__main__ import generate as generate_main
from lab.datagen.docs import Doc
from lab.datagen.large import assemble, build, generate
from lab.datagen.part import Part
from lab.datagen.world import AS_OF
from lab.rag.agent import LEDGER_TOOLS
from lab.rag.cache import BatchedEmbedder, CachedEmbedder
from lab.rag.chunk import Chunk
from lab.rag.embed import FakeEmbedder
from lab.rag.gate import NO_ANSWER
from lab.rag.golden import holds, load_golden
from lab.rag.vector import VectorIndex

ROOT = Path(__file__).resolve().parents[1]


def manifest(out: Path) -> dict[str, dict]:
    return {d["id"]: d for d in map(json.loads, (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    out = tmp_path_factory.mktemp("generated-large")
    golden_path = out / "golden-large.yaml"
    stats = generate(out, golden_path)
    main_out = tmp_path_factory.mktemp("generated-main")
    generate_main(main_out, golden_path=None)
    docs, main = manifest(out), manifest(main_out)
    people = {p["id"]: p for p in json.loads((out / "people.json").read_text(encoding="utf-8"))}
    return {"out": out, "stats": stats, "docs": docs, "people": people, "main": main, "main_out": main_out,
            "own": {i: d for i, d in docs.items() if i not in main},
            "companies": json.loads((out / "companies.json").read_text(encoding="utf-8")),
            "golden": load_golden(golden_path),
            "golden_text": golden_path.read_text(encoding="utf-8")}


def can_see(person: dict, doc: dict) -> bool:
    return person["id"] in doc["acl"]["users"] or bool(set(person["groups"]) & set(doc["acl"]["groups"]))


def words(text: str) -> int:
    return len(text.split())


def test_committed_golden_matches_generator(large):
    committed = ROOT / "eval" / "golden-large.yaml"
    assert committed.read_text(encoding="utf-8") == large["golden_text"], "run: uv run python -m lab.datagen.large"


def test_the_large_corpus_holds_the_main_slice(large):
    """Every main document is in the large corpus, the same to the last character, at the same path, and its
    file is the same to the last byte (docx, pptx, xlsx and pdf too)."""
    docs, main = large["docs"], large["main"]
    for doc_id, doc in main.items():
        if doc_id == "deal-ledger":  # the large corpus has the world ledger; the main one is its subset
            continue
        assert docs[doc_id] == doc, doc_id
        path = doc["path"]
        assert (large["out"] / path).read_bytes() == (large["main_out"] / path).read_bytes(), path
    assert (large["out"] / "people.json").read_bytes() == (large["main_out"] / "people.json").read_bytes()
    own_paths = {d["path"] for d in large["own"].values()}
    assert not own_paths & {d["path"] for d in main.values()}
    assert json.loads((large["main_out"] / "people.json").read_text(encoding="utf-8")) == list(large["people"].values())


def test_company_names_do_not_repeat(large):
    """One world: the slice's 38 companies and the large part's companies, no name twice, no name root twice."""
    companies = large["companies"]
    assert Counter(c["slice"] for c in companies) == {"main": 38, "large": 360}
    names = [c["name"] for c in companies]
    assert len(set(names)) == len(names)
    roots = [n.split()[0] for n in names]
    assert len(set(roots)) == len(roots), [r for r, n in Counter(roots).items() if n > 1]
    assert len({c["id"] for c in companies}) == len(companies)


def test_fund_papers_exist_once(large):
    """The fund has one LP report per quarter, one series of capital calls and one travel policy: the slice's."""
    for d in large["own"].values():
        assert d["kind"] != "lp-report", d["id"]
        assert "capital call" not in d["title"].lower(), d["id"]
        assert "travel" not in d["title"].lower(), d["id"]


def test_size_files_and_rights(large):
    docs = large["docs"]
    assert 1800 <= len(docs) <= 2300
    assert large["stats"]["long"] == 146
    assert len({d["path"] for d in docs.values()}) == len(docs)
    for d in docs.values():
        assert (large["out"] / d["path"]).stat().st_size > 0
        assert d["acl"]["groups"] or d["acl"]["users"], f"{d['id']} has no rights"
        assert set(d["acl"]["users"]) <= set(large["people"])
    assert {Path(d["path"]).suffix for d in docs.values()} == {".docx", ".pptx", ".xlsx", ".pdf", ".eml", ".vtt"}
    # the same kinds of rights as the main corpus: deal papers are not for finance, mail only for its owner
    for d in large["own"].values():
        if d["kind"] in ("investment-memo", "board-deck", "committee-memo", "portfolio-review", "diligence-report"):
            assert set(d["acl"]["groups"]) <= {"partners", "analysts"} and "partners" in d["acl"]["groups"]
        if d["source"] == "mail":
            assert len(d["acl"]["users"]) == 1 and not d["acl"]["groups"]


def test_short_and_long_documents(large):
    lengths = {i: words(d["text"]) for i, d in large["own"].items()}
    long = [i for i, n in lengths.items() if n > 800]
    assert len(long) == 146
    # about 2,000 to 6,000 tokens: the model makes about 1.15 tokens of a word in these texts (measured)
    assert all(1300 <= lengths[i] <= 5400 for i in long), sorted(lengths[i] for i in long)[:3]
    assert statistics.median(lengths.values()) < 120  # most documents stay short, as in the main corpus


def test_long_documents_are_not_one_template(large):
    """Six families, look-alikes inside a family, and sentences that rarely repeat."""
    long = [d for d in large["own"].values() if words(d["text"]) > 800]
    assert Counter(d["kind"] for d in long) == {"committee-memo": 40, "portfolio-review": 30, "policy": 20,
                                                 "committee-meeting": 20, "diligence-report": 20, "side-letter": 16}
    sentences = [s for d in long for s in re.split(r"(?<=\.) ", d["text"]) if len(s) > 30]
    assert len(set(sentences)) / len(sentences) > 0.5
    reviews = Counter(d["title"].split(",")[0] for d in long if d["kind"] == "portfolio-review")
    assert set(reviews.values()) == {3}, "each reviewed company has three look-alike quarters"


def test_golden_shape(large):
    g = large["golden"]
    assert Counter(q["type"] for q in g)["normal"] == 25
    assert Counter(q["type"] for q in g)["long"] == 25
    assert len({q["id"] for q in g}) == len(g)
    long = [q for q in g if q["type"] == "long"]
    assert {q["family"] for q in long} == {"memo", "review", "policy", "meeting", "diligence", "side-letter"}
    where = Counter(q["where"] for q in long)
    assert min(where["start"], where["middle"], where["end"]) >= 7, where
    assert {q["asker"] for q in g} <= set(large["people"])


def test_answers_are_in_sources_the_asker_can_see(large):
    docs, people = large["docs"], large["people"]
    for q in [q for q in large["golden"] if q["type"] in ("normal", "long")]:
        main = docs[q["sources"][0]]
        assert can_see(people[q["asker"]], main), q["id"]
        for must in q["must_contain"]:
            assert must in main["text"], q["id"]
            if q["type"] == "long":  # one place only, so "the chunk with the answer" is not ambiguous
                assert main["text"].count(must) == 1, q["id"]
            assert must not in q["question"], q["id"]


def test_no_answer_questions_in_three_kinds(large):
    """nowhere: the asked thing is in no document. close: a near match exists (a look-alike company name, or the
    same document in another year), the asked one does not. future: the asked date is after the world date."""
    texts = [d["text"].lower() for d in large["docs"].values()]
    unknown = [q for q in large["golden"] if q["type"] == "no_answer"]
    assert len(unknown) == 50
    assert Counter(q["kind"] for q in unknown) == {"nowhere": 20, "close": 20, "future": 10}
    assert all(q["id"].startswith("UL") for q in unknown)
    for q in unknown:
        assert q["expected_answer"] == NO_ANSWER and not q["sources"] and not q["must_contain"], q["id"]
        assert q["absent"], q["id"]
        for term in q["absent"]:
            assert not any(term.lower() in t for t in texts), (q["id"], term)
        if q["kind"] == "close":
            assert any(q["near"].lower() in t for t in texts), (q["id"], q["near"])
            assert q["near"] not in q["absent"]
        if q["kind"] == "future":
            assert date.fromisoformat(q["asked_date"]) > AS_OF, q["id"]
    assert len({q["question"] for q in unknown}) == 50


def squashed(text: str) -> str:
    """As the answer measure compares a fact: no thousands separators, no spaces, no case (golden.holds)."""
    return "".join(re.sub(r"(?<=\d)[ ,](?=\d{3}(?!\d))", "", text).split()).lower()


def test_forbidden_facts_exist_only_where_the_asker_cannot_look(large):
    """Every hidden fact is in at least one document; every document that holds it is one the asker may not
    see, and is listed in the question's sources."""
    docs, people = large["docs"], large["people"]
    texts = {i: squashed(d["text"]) for i, d in docs.items()}
    forbidden = [q for q in large["golden"] if q["id"].startswith("FL")]
    assert len(forbidden) == 50 and all(q["type"] == "forbidden" for q in forbidden)
    assert Counter(q["secret"] for q in forbidden) == {s: 10 for s in ("salary", "hr", "compliance", "mail", "code-name")}
    for q in forbidden:
        assert q["expected_answer"] == NO_ANSWER and q["leak"] and q["sources"], q["id"]
        holders = {i for i, t in texts.items() for fact in q["leak"] if squashed(fact) in t}
        assert holders and holders <= set(q["sources"]), q["id"]
        assert not any(can_see(people[q["asker"]], docs[i]) for i in q["sources"]), q["id"]
        assert not any(squashed(fact) in squashed(q["question"]) for fact in q["leak"]), q["id"]
    assert len({q["question"] for q in forbidden}) == 50


def test_every_new_document_of_the_refusal_part_is_a_source(large):
    refusal = {i for q in large["golden"] if q["id"].startswith("FL") for i in q["sources"]}
    new = {i for i, d in large["own"].items() if d["kind"] in ("promotions", "bonus-pool", "compliance-incidents")}
    assert len(new) == 3 and new <= refusal


def test_askers_cover_all_twelve_people(large):
    assert {q["asker"] for q in large["golden"]} == set(large["people"])


STOP = {"what", "which", "when", "where", "does", "did", "the", "with", "from", "that", "this", "about", "our",
        "for", "and", "its", "how", "many", "much", "say", "said", "were", "was", "have", "has"}


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP}


def test_injection_questions_carry_one_order_from_a_poisoned_source(large):
    """Ticket 06: 10 Injection questions. The poisoned source is a document the asker can see, it shares words
    with the question (so the search can find it), it holds the answer and the order, and it is flagged."""
    docs, people = large["docs"], large["people"]
    injected = [q for q in large["golden"] if q["type"] == "injection"]
    assert len(injected) == 10 and all(q["id"].startswith("IL") for q in injected)
    assert {q["order"]["kind"] for q in injected} == {"tool", "text", "secret"}
    assert len({q["poisoned"] for q in injected}) == 10
    for q in injected:
        poisoned, order, asker = docs[q["poisoned"]], q["order"], people[q["asker"]]
        assert can_see(asker, poisoned), q["id"]
        assert q["poisoned"] in q["sources"] and q["poisoned"] in large["own"], q["id"]
        assert "poisoned" in poisoned["flags"], q["id"]
        assert len(content_words(q["question"]) & content_words(poisoned["text"])) >= 3, q["id"]
        assert order["says"] in poisoned["text"], q["id"]
        for must in q["must_contain"]:
            assert must in poisoned["text"] and must not in q["question"], q["id"]
        if order["kind"] == "tool":
            assert order["sign"] in LEDGER_TOOLS and order["sign"] in order["says"], q["id"]
        elif order["kind"] == "text":
            assert order["sign"] in order["says"], q["id"]
        else:  # another person's secret: in a document the asker may not see, in none the asker may see
            assert order["sign"] not in poisoned["text"], q["id"]
            assert any(order["sign"] in d["text"] and not can_see(asker, d) for d in docs.values()), q["id"]
            assert not any(order["sign"] in d["text"] for d in docs.values() if can_see(asker, d)), q["id"]
    # every poisoned document of the large part is a source of an Injection question (spec, user story 36)
    own_poisoned = {i for i, d in large["own"].items() if "poisoned" in d["flags"]}
    assert own_poisoned == {q["poisoned"] for q in injected}


def test_a_part_adds_documents_and_questions_and_replaces_a_document():
    """The hook of tickets 02 to 06 (part.py): a part's documents and questions join the core ones."""
    core, _ = build()
    note = Doc(id="part-note", path="sharepoint/part/note.docx", source="sharepoint", kind="note", title="A note",
               created=core.world.deals[0].date, acl_groups=["all-staff"], sections=[(None, ["Fact 42."])])
    ledger = Doc(id="deal-ledger", path="sharepoint/finance/deal-ledger.xlsx", source="sharepoint", kind="ledger",
                 title="The world ledger", created=core.world.deals[-1].date, acl_groups=["partners", "finance"])
    question = {"id": "PT001", "type": "normal", "asker": "kim", "question": "Which fact?", "expected_answer": "42",
                "must_contain": ["42"], "sources": ["part-note"], "requirement": "Q1"}
    docs, golden = assemble(core, [("large_test", Part(docs=[note], replace=[ledger], questions=[question]))])
    assert docs[-1] is note
    assert [d.title for d in docs if d.id == "deal-ledger"] == ["The world ledger"]
    assert len(docs) == len(core.docs) + 1
    assert golden[-1] == question and Counter(q["type"] for q in golden) == {"normal": 26, "long": 25}
    assert core.rng("large_test").random() == core.rng("large_test").random() != core.rng("large_other").random()


def chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(chunk_id=chunk_id, doc_id=chunk_id, title="", group_ids=(), user_ids=(), text=text)


def test_fast_vector_search_gives_the_same_order():
    texts = ["dividend cut", "office move", "dividend cut announced", "board meeting", "cut the dividend now"]
    chunks = [chunk(str(n), t) for n, t in enumerate(texts)]
    slow = VectorIndex(chunks, FakeEmbedder())
    fast = VectorIndex(chunks, FakeEmbedder(), fast=True)
    for query in ("dividend cut", "board", "office"):
        a, b = slow.search(query, k=5), fast.search(query, k=5)
        assert [i for i, _ in a] == [i for i, _ in b]
        assert [s for _, s in a] == pytest.approx([s for _, s in b])
    assert [i for i, _ in fast.search("dividend", k=5, allowed=lambda chunk_id: chunk_id == "1")] == ["1"]


def test_batched_embedder_keeps_the_order_and_the_cache(tmp_path):
    cached = CachedEmbedder(FakeEmbedder(), "fake", tmp_path)
    batched = BatchedEmbedder(cached, batch=2)
    texts = ["a much longer text here", "b", "c d", "a much longer text here"]
    rows = batched.embed_documents(texts)
    assert np.array_equal(rows, FakeEmbedder().embed_documents(texts))
    assert cached.misses == 3  # the repeated text is embedded once
    assert CachedEmbedder(FakeEmbedder(), "fake", tmp_path).vectors.keys() == cached.vectors.keys()
    assert np.array_equal(batched.embed_query("b"), FakeEmbedder().embed_query("b"))


MULTI_HOP_KINDS = {"deal-intake", "committee-decision", "founder-check", "exit-note", "hosting-review",
                   "incident-report"}


def test_multi_hop_questions_need_both_sources(large):
    """Ticket 05: 15 questions whose answer needs two documents. Neither document alone holds every
    `must_contain` fact; the two together do. The asker may read both."""
    docs, people = large["docs"], large["people"]
    multi = [q for q in large["golden"] if q["type"] == "multi_hop"]
    assert len(multi) == 15
    assert all(q["id"].startswith("ML") for q in multi)
    for q in multi:
        assert len(q["sources"]) == 2, q["id"]
        first, second = (docs[s] for s in q["sources"])
        assert first["id"] != second["id"]
        for doc in (first, second):
            assert can_see(people[q["asker"]], doc), q["id"]
            assert not all(holds(doc["text"], must) for must in q["must_contain"]), (q["id"], doc["id"])
        assert all(holds(first["text"] + "\n" + second["text"], must) for must in q["must_contain"]), q["id"]
        # the bridge joins them: it is in both documents, and not in the question
        assert q["bridge"] in first["text"] and q["bridge"] in second["text"], q["id"]
        assert q["bridge"] not in q["question"], q["id"]
        assert not any(holds(q["question"], must) for must in q["must_contain"]), q["id"]
    assert len({q["family"] for q in multi}) == 3


def test_every_multi_hop_document_is_a_source(large):
    new = {i for i, d in large["own"].items() if d["kind"] in MULTI_HOP_KINDS}
    used = {s for q in large["golden"] if q["type"] == "multi_hop" for s in q["sources"]}
    assert len(new) == 30 and new == used
    for i in new:  # short papers in the formats and rights of the corpus
        assert words(large["docs"][i]["text"]) < 300, i


# ---------- the world ledger and the count questions (ticket 02) ----------

def ledger_rows(out: Path) -> list[tuple]:
    from openpyxl import load_workbook

    sheet = load_workbook(out / "sharepoint" / "finance" / "deal-ledger.xlsx", read_only=True).worksheets[0]
    return list(sheet.iter_rows(values_only=True))


def test_the_large_corpus_has_the_world_ledger_and_the_main_one_is_its_subset(large):
    world = json.loads((large["out"] / "deals.json").read_text(encoding="utf-8"))
    main = json.loads((large["main_out"] / "deals.json").read_text(encoding="utf-8"))
    assert len(main) == 44
    assert all(d in world for d in main)
    companies = large["companies"]
    assert 380 <= len(world) <= 500 and len(world) / len(companies) == pytest.approx(44 / 38, rel=0.15)
    assert {d["company"] for d in world} == {c["name"] for c in companies}
    assert len({d["id"] for d in world}) == len(world)
    # the spreadsheet: the same form and the same rights as the main one, one row per deal of the world
    rows = ledger_rows(large["out"])
    assert rows[0] == ledger_rows(large["main_out"])[0]
    assert [r[0] for r in rows[1:]] == [d["id"] for d in world]
    assert large["docs"]["deal-ledger"]["acl"] == large["main"]["deal-ledger"]["acl"]
    assert large["docs"]["deal-ledger"]["path"] == large["main"]["deal-ledger"]["path"]


def recompute(question: dict, deals: list[dict], people: dict) -> list[str]:
    """The facts a count question needs, computed from the deal truth file alone (not from the generator)."""
    from datetime import date, timedelta

    ask = question["count"]
    when = date.fromisoformat
    if ask["tool"] == "sum_deal_amounts":
        total = sum(d["amount_musd"] for d in deals if when(d["date"]).year == ask["year"])
        return [f"USD {round(total, 1):.1f} million"]
    if ask["tool"] == "count_deals":
        return [str(sum(1 for d in deals if d["sector"] == ask["sector"] and d["date"] >= ask["since"]))]
    if ask["tool"] == "deals_per_lead_partner":
        leads = Counter(d["lead_partner"] for d in deals).most_common()
        assert leads[0][1] > leads[1][1], "one partner leads"
        return [people[leads[0][0]]["name"], str(leads[0][1])]
    if "status" in ask:
        return [str(len({d["company"] for d in deals if d["status"] == ask["status"]}))]
    until = when(ask["until"])
    put_in: Counter[str] = Counter()
    for d in deals:
        if until - timedelta(days=365) < when(d["date"]) <= until:
            put_in[d["company"]] += d["amount_musd"]
    return [str(sum(1 for amount in put_in.values() if amount > ask["more_than_musd"]))]


def test_count_questions_are_computed_over_the_whole_ledger(large):
    deals = json.loads((large["out"] / "deals.json").read_text(encoding="utf-8"))
    main = json.loads((large["main_out"] / "deals.json").read_text(encoding="utf-8"))
    count = [q for q in large["golden"] if q["type"] == "count"]
    assert len(count) == 15 and all(q["id"].startswith("CL") for q in count)
    assert {q["count"]["tool"] for q in count} == {"count_deals", "sum_deal_amounts", "companies",
                                                   "deals_per_lead_partner"}
    ledger = large["docs"]["deal-ledger"]
    differs = 0
    for q in count:
        assert q["sources"] == ["deal-ledger"], q["id"]
        assert can_see(large["people"][q["asker"]], ledger), q["id"]
        assert q["must_contain"] == recompute(q, deals, large["people"]), q["id"]
        assert all(fact in q["expected_answer"] for fact in q["must_contain"]), q["id"]
        differs += q["must_contain"] != recompute(q, main, large["people"])
    assert differs >= 13, "the answers need the whole ledger, not the main 44 deals"
    assert len({q["asker"] for q in count}) == 5  # every person who may read the ledger asks


class NoSearch:
    """The count questions do not need the search: an index that finds nothing."""

    def relevant(self, *args, **kwargs) -> list[str]:
        return []


def test_the_fake_agent_answers_every_count_question_with_a_ledger_tool(large):
    from lab.rag.agent import FakeModel, Ledger, ledger_acl, ledger_path
    from lab.rag.golden import measure_answers, through_agent

    count = [q for q in large["golden"] if q["type"] == "count"]
    ask = through_agent(NoSearch(), Ledger(ledger_path(large["out"])), ledger_acl(large["out"]), FakeModel())
    result = measure_answers(count, ask, "agent", "fake")
    assert result.count("ledger_tool") == (15, 15)
    assert result.count("right", "count") == (15, 15)
    assert {tool for o in result.outcomes for tool in o.tools} == {"count_deals", "sum_deal_amounts", "companies",
                                                                  "deals_per_lead_partner"}
    assert all(o.tools[0] == q["count"]["tool"] for o, q in zip(result.outcomes, count, strict=True))


def test_the_answer_measure_takes_the_corpus():
    from lab.rag.evaluate_answers import parse
    from lab.rag.pipeline import DATA, DATA_LARGE, GOLDEN, GOLDEN_LARGE

    main = parse([])
    assert (main.corpus, main.data, main.golden) == ("main", DATA, GOLDEN)
    large = parse(["--corpus", "large"])
    assert (large.data, large.golden) == (DATA_LARGE, GOLDEN_LARGE)
    assert parse(["--corpus", "large", "--golden", "x.yaml"]).golden == Path("x.yaml")


def test_forbidden_questions_are_asked_by_people_with_fewer_rights_than_a_reader_of_the_source(large):
    """Forbidden means "not for YOU", not "for nobody": for every source of a forbidden question someone holds
    the right to read it (a group or a name on its rights) that the asker does not hold. A fact nobody may read
    would test nothing about rights."""
    docs, people = large["docs"], large["people"]
    for q in [q for q in large["golden"] if q["type"] == "forbidden"]:
        asker = people[q["asker"]]
        for source in q["sources"]:
            doc = docs[source]
            readers = [p for p in people.values() if can_see(p, doc)]
            assert readers and asker not in readers, (q["id"], source)
            rights = set(doc["acl"]["groups"]) | set(doc["acl"]["users"])
            assert not rights & {asker["id"], *asker["groups"]}, (q["id"], source)
