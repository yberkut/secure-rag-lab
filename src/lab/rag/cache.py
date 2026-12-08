"""A cache for vectors, so a second run does not embed the same text again (25 s for our corpus).

It is safe because a vector depends only on the model and the text: same model + same text = same vector.
The key is a hash of (model name, "query" or "passage", text). A new model gets a new file, so old vectors
never mix with new ones. The file lives in .cache/ (not in git). Delete it to start clean.
"""

from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

import numpy as np

from .embed import Embedder

CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache" / "vectors"
CACHE_DIR_LARGE = CACHE_DIR.parent / "vectors-large"  # the large corpus has its own file (decision 0011)


class CachedEmbedder:
    """Implements Embedder. Asks the real embedder only for texts it has not seen."""

    def __init__(self, embedder: Embedder, model_name: str, cache_dir: Path = CACHE_DIR):
        self.embedder = embedder
        self.model_name = model_name
        self.path = cache_dir / (model_name.replace("/", "--") + ".npz")
        self.vectors: dict[str, np.ndarray] = {}
        if self.path.exists():
            with np.load(self.path) as saved:
                self.vectors = dict(zip(saved["keys"].tolist(), saved["vectors"]))
        self.misses = 0  # how many texts went to the real model in this run

    def key(self, kind: str, text: str) -> str:
        return hashlib.sha256(f"{self.model_name}\0{kind}\0{text}".encode()).hexdigest()

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        missing = list(dict.fromkeys(t for t in texts if self.key("passage", t) not in self.vectors))
        if missing:
            for text, vector in zip(missing, self.embedder.embed_documents(missing)):
                self.vectors[self.key("passage", text)] = vector
            self.misses += len(missing)
            self.save()
        return np.array([self.vectors[self.key("passage", t)] for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        key = self.key("query", text)
        if key not in self.vectors:
            self.vectors[key] = self.embedder.embed_query(text)
            self.misses += 1
            self.save()
        return self.vectors[key]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(self.path, keys=np.array(list(self.vectors)), vectors=np.array(list(self.vectors.values())))


class BatchedEmbedder:
    """For the LARGE corpus (decision 0011). Wraps a CachedEmbedder:

    - documents go in batches, and the cache is saved after each batch: a stopped run keeps its work;
    - shortest texts first: the model pads every text in its batch to the longest one, so texts of
      similar length waste less work;
    - it prints progress and the time spent to stderr;
    - questions are kept in memory only: saving the whole cache file after every question is slow.
    """

    def __init__(self, cached: CachedEmbedder, batch: int = 4096):
        self.cached, self.batch = cached, batch
        self.queries: dict[str, np.ndarray] = {}
        self.seconds = 0.0  # time spent on new texts in this run

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        new = len({t for t in texts if self.cached.key("passage", t) not in self.cached.vectors})
        rows: list = [None] * len(texts)
        started, done = time.perf_counter(), 0
        for start in range(0, len(order), self.batch):
            part = order[start:start + self.batch]
            before = self.cached.misses
            for i, vector in zip(part, self.cached.embed_documents([texts[i] for i in part])):
                rows[i] = vector
            done += self.cached.misses - before
            if new:
                print(f"  embedded {done:,} of {new:,} new texts, {time.perf_counter() - started:,.0f} s",
                      file=sys.stderr, flush=True)
        self.seconds += time.perf_counter() - started if new else 0.0
        return np.array(rows)

    def embed_query(self, text: str) -> np.ndarray:
        if text not in self.queries:
            self.queries[text] = self.cached.embedder.embed_query(text)
        return self.queries[text]
