"""The embedding model: text in, vector out. The search code sees only the Embedder protocol.

The real model is BAAI/bge-small-en-v1.5. It runs on this machine through fastembed (ONNX Runtime).
The same object also gives the model's own tokenizer, because the model's limit is counted in its tokens.
"""

from __future__ import annotations

import zlib
from pathlib import Path
from typing import Protocol

import numpy as np
from fastembed import TextEmbedding
from tokenizers import Tokenizer as HfTokenizer

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_CACHE = Path(__file__).resolve().parents[3] / ".cache" / "fastembed"  # not in git; first use downloads it


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """One row per text."""

    def embed_query(self, text: str) -> np.ndarray:
        """One vector. It must come from the same model as the document vectors."""


class Tokenizer(Protocol):
    def spans(self, text: str) -> list[tuple[int, int]]:
        """For every token: where it starts and ends in the text (character positions)."""


class LocalModel:
    """Implements both Embedder and Tokenizer with one local model."""

    def __init__(self, name: str = MODEL_NAME, cache_dir: Path = MODEL_CACHE):
        self._model = TextEmbedding(name, cache_dir=str(cache_dir))
        own = self._model.model.tokenizer  # cuts every input at the model's limit, without a warning
        self.max_tokens = own.truncation["max_length"] - own.num_special_tokens_to_add(is_pair=False)
        # A copy that does not cut: the chunker must see every token of a long document.
        self._tokenizer = HfTokenizer.from_str(own.to_str())
        self._tokenizer.no_truncation()

    def spans(self, text: str) -> list[tuple[int, int]]:
        return self._tokenizer.encode(text, add_special_tokens=False).offsets

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return np.array(list(self._model.passage_embed(texts)))

    def embed_query(self, text: str) -> np.ndarray:
        return next(iter(self._model.query_embed(text)))


class FakeEmbedder:
    """TEST FAKE: no model. Each word adds 1 to one of `size` slots, so texts with the same words get
    close vectors. It does not know meaning: "payout" and "dividend" land in different slots.
    """

    def __init__(self, size: int = 64):
        self.size = size

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return np.array([self.embed_query(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        vector = np.zeros(self.size)
        for word in text.lower().split():
            vector[zlib.crc32(word.encode()) % self.size] += 1  # crc32: the same slot on every run
        return vector
