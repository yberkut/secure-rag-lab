"""The whole indexing pipeline in one place: crack -> chunk -> (context) -> index.

    docs     what cracking gave
    chunks   the ORIGINAL chunks: what the user and the LLM see
    index    the search index, built over the chunk text WITH context (if any). Same chunk ids.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .chunk import CHUNK_SIZE, OVERLAP, Chunk, chunk_all
from .contextualize import FakeContextualizer, PrefixContextualizer, contextualize
from .crack import Document
from .embed import Embedder, Tokenizer
from .search import SearchIndex

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "generated"
GOLDEN = ROOT / "eval" / "golden.yaml"
# The LARGE corpus next to the main one (decision 0011): `uv run python -m lab.datagen.large`.
DATA_LARGE = ROOT / "data" / "generated-large"
GOLDEN_LARGE = ROOT / "eval" / "golden-large.yaml"
CONTEXTS = ("none", "prefix", "fake-llm")


@dataclass
class Pipeline:
    docs: dict[str, Document]
    chunks: dict[str, Chunk]
    index: SearchIndex


def build(docs: list[Document], tokenizer: Tokenizer, embedder: Embedder, chunker: str = "fixed",
          size: int = CHUNK_SIZE, overlap: int = OVERLAP, context: str = "none", fast: bool = False) -> Pipeline:
    by_id = {d.doc_id: d for d in docs}
    chunks = chunk_all(docs, tokenizer, chunker, size, overlap)
    indexed = chunks
    if context == "prefix":
        indexed = contextualize(chunks, by_id, PrefixContextualizer())
    elif context == "fake-llm":
        indexed = contextualize(chunks, by_id, FakeContextualizer(tokenizer))
    return Pipeline(by_id, {c.chunk_id: c for c in chunks}, SearchIndex(indexed, embedder, fast=fast))
