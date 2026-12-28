"""One way to open a corpus: the documents' index, the deal ledger and its rights (decision 0018).

    corpus = open_corpus()            # the main corpus; open_corpus("large"): the whole world around it
    corpus.index                      # the served index (pipeline.SERVED), brought up to date first
    corpus.tools(user("ruth"))        # the agent's tools for one user

Every command that answers a question and the Answer measure come through here, so what is measured is what is served.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from .agent import Ledger, Tool, ledger_acl, ledger_path, make_tools
from .golden import GOLDEN, GOLDEN_LARGE
from .ingest import STORE, load_index, run_pass
from .pipeline import DATA, DATA_LARGE
from .rights import User
from .search import MIN_KEYWORD_SCORE, SearchIndex


@dataclass(frozen=True)
class CorpusFiles:
    data: Path
    golden: Path
    store: Path  # one index store per corpus, so switching corpora does not embed again
    fast: bool  # numpy cosine (vector.py)


CORPORA = {"main": CorpusFiles(DATA, GOLDEN, STORE, fast=False),
           "large": CorpusFiles(DATA_LARGE, GOLDEN_LARGE, STORE.with_name("index-large"), fast=True)}


@dataclass(frozen=True)
class Corpus:
    index: SearchIndex
    ledger: Ledger
    ledger_acl: dict

    def tools(self, who: User, min_keyword_score: float | None = MIN_KEYWORD_SCORE) -> dict[str, Tool]:
        return make_tools(who, self.index, self.ledger, self.ledger_acl, min_keyword_score)


def open_corpus(files: CorpusFiles | str = "main", model=None) -> Corpus:
    """One incremental pass (quick when nothing changed), then load the store.
    `model`: a LocalModel that is already loaded (it is the tokenizer and the embedder). None: load one."""
    from .embed import LocalModel

    files = CORPORA[files] if isinstance(files, str) else files
    model = model or LocalModel()
    counters = run_pass(files.data, files.store, model, model)
    if counters.dead_letter:
        print(f"warning: {counters.failed_documents} documents failed; see {files.store / 'dead-letter.json'}",
              file=sys.stderr)
    return Corpus(load_index(files.store, model, files.fast), Ledger(ledger_path(files.data)), ledger_acl(files.data))
