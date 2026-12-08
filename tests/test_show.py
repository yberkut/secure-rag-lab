"""The look-at-each-step CLI: it finds documents and prints what each step made."""

from __future__ import annotations

import pytest

from lab.rag import show
from lab.rag.crack import Document, Unit


DOC = Document("memo-x", "A memo", "sharepoint/deals/x/memo-x.docx", (), (), "A memo\nSummary\nWe invest.",
               (Unit("", "A memo"), Unit("Summary", "Summary\nWe invest.")))


def test_find_by_id_or_by_path_with_either_slash():
    assert show.find([DOC], "memo-x") is DOC
    assert show.find([DOC], "sharepoint\\deals\\x\\memo-x.docx") is DOC
    with pytest.raises(SystemExit):
        show.find([DOC], "nothing")


def test_crack_prints_text_or_units(capsys):
    show.crack(DOC, lines=2, units=False)
    out = capsys.readouterr().out
    assert "A memo\nSummary\n... (1 more lines)" in out
    show.crack(DOC, lines=40, units=True)
    assert "unit   1  section='Summary'  Summary / We invest." in capsys.readouterr().out


def test_chunks_show_borders_and_token_counts(word_tokenizer, capsys):
    show.chunks(DOC, word_tokenizer, "structure", size=3, overlap=0)
    out = capsys.readouterr().out
    assert "memo-x: 5 tokens -> 2 chunks (structure, size 3, overlap 0)" in out
    assert "#0001     3 tokens  section: Summary" in out
