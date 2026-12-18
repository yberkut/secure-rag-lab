"""The hook for parts of the LARGE corpus (decision 0014).

The large corpus is the whole world: the main slice, the large part (large.py) and PARTS. A part adds its own
documents and its own questions, for one kind of question (versions, multi-hop, injection, ...).

To add a part, write a module `src/lab/datagen/large_<name>.py` with one function:

    def build_part(world: LargeWorld) -> Part: ...

The large generator finds it by its name and calls it; no shared file changes. Parts run in the order of their
module names; their documents follow the core documents in the manifest and their questions follow the core
questions in eval/golden-large.yaml. Rules for a part:

    - Draw only from `world.rng("<name>")`: its own random.Random. Adding a part never changes another one.
    - Read the core world (`world.world`, `world.docs`, ...), never the documents of another part.
    - Give your questions ids with your own prefix (e.g. "VL001"), so ids do not clash.
    - Every new document is a source of at least one question (spec, user story 36).
"""

from __future__ import annotations

import importlib
import pkgutil
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from .docs import Doc
from .world import PEOPLE_BY_ID, Company, World, groups_of


def rng_for(seed: int, name: str) -> random.Random:
    """Random numbers of one module: the world seed plus the module's fixed name (a str seed is stable)."""
    return random.Random(f"{seed}:{name}")


@dataclass(frozen=True)
class LargeWorld:
    """What every part may read. The core of the large corpus, before any part is added."""

    seed: int  # the world seed (world.SEED), the same for both sizes
    world: World  # the whole world: every company and every deal, main and large
    main: World  # the slice: the 38 companies and 44 deals of the main corpus
    main_docs: tuple[Doc, ...]  # the main corpus, byte for byte as `python -m lab.datagen` writes it
    short: tuple[Doc, ...]  # short documents of the large part
    longs: tuple[tuple[Doc, str, str], ...]  # long documents of the large part: (doc, family, words that name it)

    @property
    def docs(self) -> list[Doc]:
        """Every core document of the large corpus, in manifest order."""
        return [*self.main_docs, *self.short, *(d for d, _, _ in self.longs)]

    @property
    def large_companies(self) -> list[Company]:
        main = {c.id for c in self.main.companies}
        return [c for c in self.world.companies if c.id not in main]

    def rng(self, name: str) -> random.Random:
        """The part's own random numbers: the world seed plus the part's fixed name."""
        return rng_for(self.seed, name)

    @staticmethod
    def can_see(user_id: str, doc: Doc) -> bool:
        return user_id in doc.acl_users or bool(groups_of(user_id) & set(doc.acl_groups))

    @staticmethod
    def readers(doc: Doc) -> list[str]:
        """Everyone who may read the document, in the order of world.PEOPLE."""
        return [u for u in PEOPLE_BY_ID if LargeWorld.can_see(u, doc)]


@dataclass
class Part:
    """What a part adds to the large corpus."""

    docs: list[Doc] = field(default_factory=list)  # new documents (new ids and paths)
    replace: list[Doc] = field(default_factory=list)  # documents that take the place of a core one with the same id
    files: dict[str, str] = field(default_factory=dict)  # more files next to manifest.jsonl: relative path -> text
    questions: list[dict] = field(default_factory=list)  # golden questions, in the shape of golden.py


PartBuilder = Callable[[LargeWorld], Part]


def golden_question(id_: str, type_: str, asker: str, question: str, answer: str, must: list[str],
                    sources: list[str], requirement: str, *, label: dict | None = None, **extra) -> dict:
    """One question in the shape of the golden set: the keys every question has, in their order, then the keys
    of its type (`extra`, e.g. `leak`, `stale`, `order`). `label`: the keys that sort a question inside its type
    (family, kind, secret); they stand right after `type`."""
    return {"id": id_, "type": type_, **(label or {}), "asker": asker, "question": question,
            "expected_answer": answer, "must_contain": list(must), "sources": list(sources),
            "requirement": requirement, **extra}


def discover_parts() -> list[tuple[str, PartBuilder]]:
    """Every module large_<name>.py of this package with a build_part function, sorted by name."""
    package = __name__.rsplit(".", 1)[0]
    found = []
    for info in sorted(pkgutil.iter_modules(importlib.import_module(package).__path__), key=lambda m: m.name):
        if info.name.startswith("large_"):
            module = importlib.import_module(f"{package}.{info.name}")
            if hasattr(module, "build_part"):
                found.append((info.name, module.build_part))
    return found
