"""The whole indexing pipeline in one place: crack -> chunk -> (context) -> index.

    docs     what cracking gave
    chunks   the ORIGINAL chunks: what the user and the LLM see
    index    the search index: it reads the chunk text WITH context (if any) and gives back the original chunks.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .chunk import CHUNK_SIZE, CHUNKERS, OVERLAP, Chunk
from .contextualize import FakeContextualizer, PrefixContextualizer, contextualize
from .crack import Document
from .embed import MODEL_NAME, Embedder, Tokenizer
from .search import SearchIndex

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "generated"
GOLDEN = ROOT / "eval" / "golden.yaml"
# The LARGE corpus next to the main one (decision 0011): `uv run python -m lab.datagen.large`.
DATA_LARGE = ROOT / "data" / "generated-large"
GOLDEN_LARGE = ROOT / "eval" / "golden-large.yaml"
CONTEXTS = ("none", "prefix", "fake-llm")


@dataclass(frozen=True)
class IndexConfig:
    """Everything that decides what stands in the index, besides the documents. The defaults ARE the served index:
    the commands, the measures and the tests all start from SERVED (decision 0018). It is part of each document's
    fingerprint (ingest.py), so a change here makes the stored index again."""

    chunker: str = "fixed"
    size: int = CHUNK_SIZE
    overlap: int = OVERLAP
    context: str = "prefix"  # decision 0016
    model: str = MODEL_NAME  # the embedding model


SERVED = IndexConfig()


def cut(doc: Document, tokenizer: Tokenizer, config: IndexConfig = SERVED) -> tuple[list[Chunk], list[Chunk]]:
    """One document -> its chunks as they are, and the same chunks as the search reads them (with context)."""
    chunks = CHUNKERS[config.chunker](doc, tokenizer, config.size, config.overlap)
    if config.context == "none":
        return chunks, chunks
    contextualizer = {"prefix": PrefixContextualizer, "fake-llm": lambda: FakeContextualizer(tokenizer)}[config.context]()
    return chunks, contextualize(chunks, {doc.doc_id: doc}, contextualizer)


@dataclass
class Pipeline:
    docs: dict[str, Document]
    chunks: dict[str, Chunk]
    index: SearchIndex


def build(docs: list[Document], tokenizer: Tokenizer, embedder: Embedder, config: IndexConfig = SERVED,
          fast: bool = False) -> Pipeline:
    """An index in memory, for a measure of any config. The served one comes from the store: corpus.open_corpus."""
    chunks, indexed = [], []
    for doc in docs:
        plain, with_context = cut(doc, tokenizer, config)
        chunks += plain
        indexed += with_context
    return Pipeline({d.doc_id: d for d in docs}, {c.chunk_id: c for c in chunks},
                    SearchIndex(chunks, embedder, fast=fast, indexed=indexed))
