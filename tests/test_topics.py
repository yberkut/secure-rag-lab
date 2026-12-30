"""The topics (docs/topics) join the decisions, the tests, the C4 model and the posts. A link that leads nowhere fails here."""

import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "docs" / "topics"
FILES = sorted(p for p in TOPICS.glob("*.md") if p.name != "README.md")


def head(text: str) -> dict:
    """The YAML head of a topic file."""
    return yaml.safe_load(text.split("---\n")[1])


def c4(root: Path) -> tuple[set[str], set[str]]:
    """The ids of the elements and the keys of the views of the C4 model."""
    workspace = json.loads((root / "docs/structurizr/workspace.json").read_text(encoding="utf-8"))
    ids: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            # A relationship has an id of its own here; only an element has a name.
            if "name" in node and "structurizr.dsl.identifier" in node.get("properties", {}):
                ids.add(node["properties"]["structurizr.dsl.identifier"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(workspace["model"])
    views = {v["key"] for group in workspace["views"].values() if isinstance(group, list) for v in group if "key" in v}
    return ids, views


def sections(root: Path) -> set[str]:
    """The headings of docs/architecture.md, as GitHub writes them in a link."""
    text = (root / "docs/architecture.md").read_text(encoding="utf-8")
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}


def problems(file: Path, root: Path) -> list[str]:
    """Everything in a topic file that points at nothing."""
    topic, found = head(file.read_text(encoding="utf-8")), []
    if topic["id"] != file.stem:
        found.append(f"id {topic['id']}")
    for number in topic["decisions"]:
        if len(list((root / "docs/adr").glob(f"{number}-*.md"))) != 1:
            found.append(f"decision {number}")
    found += [f"test {t}" for t in topic["tests"] if not (root / t).is_file()]
    ids, views = c4(root)
    if topic["c4"]["view"] not in views:
        found.append(f"view {topic['c4']['view']}")
    if topic["c4"]["section"] not in sections(root):
        found.append(f"section {topic['c4']['section']}")
    found += [f"element {e}" for e in [topic["c4"]["place"], *topic["c4"]["elements"]] if e not in ids]
    for post in topic["posts"]:
        if not isinstance(post["date"], date):
            found.append(f"date {post['date']}")
        found += [f"file {post[key]}" for key in ("text", "picture") if not (file.parent / post[key]).is_file()]
        if not post["alt"].strip():
            found.append("alt text")
        for url in [post["url"], *(a["url"] for a in post["answers"])]:
            if url is not None and not url.startswith("https://"):
                found.append(f"address {url}")
    return found


def test_there_is_a_topic():
    assert FILES


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_every_link_of_a_topic_leads_somewhere(file):
    assert problems(file, ROOT) == []


@pytest.mark.parametrize(("good", "broken", "says"), [
    ('"0006"', '"0099"', "decision 0099"),
    ("tests/test_access.py", "tests/test_gone.py", "test tests/test_gone.py"),
    ("view: FilteredSearch", "view: Gone", "view Gone"),
    ("section: 8-how", "section: 9-how", "section 9-how-the-rights-filter-the-search"),
    ("place: rag.core.rights", "place: rag.core.gone", "element rag.core.gone"),
    ("text: posts/2026", "text: posts/1999", "file posts/1999-12-29-rights-filter.txt"),
    ("url: null", "url: linkedin.com/x", "address linkedin.com/x"),
])
def test_a_broken_link_is_found(tmp_path, good, broken, says):
    """The check itself is checked: each kind of link, broken on purpose, one at a time."""
    copy = tmp_path / "topics"
    shutil.copytree(TOPICS, copy)
    file = copy / "rights-filter.md"
    text = file.read_text(encoding="utf-8")
    assert good in text
    file.write_text(text.replace(good, broken, 1), encoding="utf-8")
    assert problems(file, ROOT) == [says]
