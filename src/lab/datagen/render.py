"""Write each Doc as a real file: docx, pptx, xlsx, pdf, eml, vtt."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor
from fpdf import FPDF
from openpyxl import Workbook
from pptx import Presentation

from .docs import Doc
from .world import PEOPLE


def manifest_record(d: Doc) -> dict:
    """One line of manifest.jsonl: the plain text and the rights of a document."""
    return {
        "id": d.id,
        "path": d.path,
        "source": d.source,
        "kind": d.kind,
        "title": d.title,
        "created": d.created.isoformat(),
        "acl": {"groups": d.acl_groups, "users": d.acl_users},
        "flags": d.meta.get("flags", []),
        "text": d.text(),
    }


def write_corpus(docs: list[Doc], out: Path) -> None:
    """Every document as a file, manifest.jsonl and people.json. Both corpora are written by this one function."""
    with (out / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for d in docs:
            render(d, out)
            f.write(json.dumps(manifest_record(d), ensure_ascii=False) + "\n")
    (out / "people.json").write_text(json.dumps(
        [{"id": p.id, "name": p.name, "title": p.title, "groups": [*p.groups, "all-staff"]} for p in PEOPLE],
        indent=2), encoding="utf-8")


def render(doc: Doc, out_dir: Path) -> Path:
    path = out_dir / doc.path
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix
    {
        ".docx": _docx,
        ".pptx": _pptx,
        ".xlsx": _xlsx,
        ".pdf": _pdf,
        ".eml": _eml,
        ".vtt": _vtt,
    }[suffix](doc, path)
    return path


def _docx(doc: Doc, path: Path) -> None:
    d = Document()
    d.core_properties.title = doc.title
    d.add_heading(doc.title, level=1)
    for heading, paras in doc.sections:
        if heading:
            d.add_heading(heading, level=2)
        for p in paras:
            d.add_paragraph(p)
    for text in doc.hidden:
        run = d.add_paragraph().add_run(text)
        run.font.size = Pt(1)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    d.save(path)


def _pptx(doc: Doc, path: Path) -> None:
    prs = Presentation()
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = doc.title
    for heading, paras in doc.sections:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = heading or ""
        body = slide.placeholders[1].text_frame
        body.text = paras[0]
        for p in paras[1:]:
            body.add_paragraph().text = p
    prs.save(path)


def _xlsx(doc: Doc, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    header, rows = doc.table
    ws.append(header)
    for r in rows:
        ws.append([_cell(v) for v in r])
    wb.properties.title = doc.title
    wb.save(path)


def _cell(v: str):
    """Numbers as numbers, so the sheet can be summed."""
    try:
        return float(v.replace(",", "")) if v.replace(",", "").replace(".", "", 1).isdigit() else v
    except ValueError:
        return v


def _pdf(doc: Doc, path: Path) -> None:
    pdf = FPDF()
    pdf.set_title(doc.title)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, doc.title, new_x="LMARGIN", new_y="NEXT")
    for heading, paras in doc.sections:
        if heading:
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 12)
            pdf.multi_cell(0, 7, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        for p in paras:
            pdf.multi_cell(0, 6, p, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def _eml(doc: Doc, path: Path) -> None:
    m = doc.meta
    msg = EmailMessage()
    msg["From"] = m["from"]
    msg["To"] = ", ".join(m["to"])
    msg["Subject"] = doc.title
    msg["Message-ID"] = m["message_id"]
    when = datetime.fromisoformat(m["date"]).replace(hour=9, tzinfo=UTC)
    msg["Date"] = format_datetime(when)
    msg.set_content("\n".join(p for _, paras in doc.sections for p in paras) + "\n")
    path.write_bytes(bytes(msg))


def _vtt(doc: Doc, path: Path) -> None:
    lines = ["WEBVTT", "", f"NOTE {doc.title}", ""]
    t = 0
    for i, (who, text) in enumerate(doc.meta["cues"], start=1):
        start, end = t, t + 8
        lines += [str(i), f"{_ts(start)} --> {_ts(end)}", f"<v {who}>{text}", ""]
        t = end + 1
    path.write_text("\n".join(lines), encoding="utf-8")


def _ts(seconds: int) -> str:
    return f"00:{seconds // 60:02d}:{seconds % 60:02d}.000"
