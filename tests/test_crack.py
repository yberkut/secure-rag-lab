"""Cracking is right when the text from each real file has the same words as the generator's truth."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from lab.rag.crack import crack_units, join, load_documents


def words(text: str) -> list[str]:
    # Excel keeps a number, not its look: 7.0 comes back as 7, and "612,000" as 612000.
    # So compare numbers by value.
    return [str(float(w.replace(",", ""))) if re.fullmatch(r"[\d,]+(\.\d+)?", w) else w for w in text.split()]


def test_every_file_gives_the_true_text(data_dir):
    truth = {row["id"]: row for row in map(json.loads, (data_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    docs = load_documents(data_dir)
    assert len(docs) == len(truth) == 256  # 251 short documents + 5 long ones (datagen/long_docs.py)
    assert set(Counter(Path(d.path).suffix for d in docs)) == {".docx", ".pptx", ".xlsx", ".pdf", ".eml", ".vtt"}
    for d in docs:
        assert words(d.text) == words(truth[d.doc_id]["text"]), d.path


def test_rights_travel_with_the_document(data_dir):
    docs = {d.doc_id: d for d in load_documents(data_dir)}
    assert docs["compensation-2026"].group_ids == ("hr",)
    assert docs["compensation-2026"].user_ids == ("mara",)
    assert docs["mail-001-leo"].group_ids == () and docs["mail-001-leo"].user_ids == ("leo",)


# --- units: the natural pieces of a file, for the structure-aware chunker ---


def test_units_join_back_to_the_text(data_dir):
    for d in load_documents(data_dir):
        assert join(list(d.units)) == d.text, d.path


def test_docx_units_are_sections_under_headings(data_dir):
    units = crack_units(data_dir / "sharepoint/committee/ic-memo-talvik.docx")
    assert units[0].section == "" and units[0].text.startswith("Investment committee memo: Talvik Robotics")
    assert [u.section for u in units[1:4]] == ["1. Executive summary", "2. Market", "3. Product"]
    assert units[5].text.startswith("5. Unit economics\n") and "Gross margin was 58 percent" in units[5].text


def test_pdf_units_find_headings_but_not_wrapped_lines(data_dir):
    units = crack_units(data_dir / "sharepoint/policies/compliance-manual.pdf")
    assert [u.section for u in units] == ["", "Personal trading", "Gifts", "Communications"]
    assert "at least two\nbusiness days" in units[1].text  # a wrapped line stays inside its section
    policy = crack_units(data_dir / "sharepoint/policies/travel-policy-2026.pdf")
    assert [u.section for u in policy][1:3] == ["1. Purpose", "2. Scope"] and len(policy) == 13


def test_xlsx_title_and_header_row_repeat(data_dir):
    units = crack_units(data_dir / "sharepoint/finance/deal-ledger.xlsx")
    assert [u.repeat for u in units[:3]] == [True, True, False]
    assert units[1].text.startswith("Deal ID | Company") and units[2].text.startswith("d01 | ")


def test_slides_turns_and_mail_parts(data_dir):
    deck = next((data_dir / "sharepoint/deals").rglob("*.pptx"))
    slides = crack_units(deck)
    assert slides[0].section == "" and slides[1].section == "Key numbers"
    turns = crack_units(data_dir / "calls/2024-01-27-jorvane-route.vtt")
    assert len(turns) == 7 and turns[1].text.startswith("Ingrid Okafor: ")  # title + 6 speaker turns
    head, body = crack_units(data_dir / "mail/dana/m002.eml")
    assert head.text.split("\n")[1].startswith("From: ") and body.text.startswith("Hi Dana,")
