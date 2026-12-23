"""Incremental ingestion: a manifest with a fingerprint per file, retries with backoff, a dead-letter list.

One pass:
    1. For every document in the data folder, make a fingerprint: sha256 of the file bytes + its rights,
       title and path + the chunk settings. A change in the rights also counts as a change (requirement O2).
    2. The same fingerprint as last time: skip the file. Nothing is cracked, chunked or embedded.
    3. A new or changed file: crack, chunk, embed, and REPLACE all its chunks in the store. Chunk ids are
       "doc_id#0000", so the new chunks overwrite the old ones; old chunks past the new end are removed.
    4. A file that was in the manifest but is gone now: all its chunks leave the store.
    5. The search reads every chunk with its context in front: the document's title and folder (decision 0016).
       The chunk itself is stored as it is, and the context next to it.
    6. Embedding goes in batches. Each batch is one call through `with_retry`.

Retries (`with_retry`):
    - Retry only errors that may pass by themselves: rate limit (HTTP 429) and timeout.
      Any other error is raised at once: the same request would fail the same way again.
    - Wait longer after every failure (exponential backoff), with a random part (jitter) so that many
      workers do not come back at the same moment. Stop after a fixed number of attempts.
    - The wait goes through `sleep`, which tests replace, so tests do not wait.
A document that still fails goes to the dead-letter list. The pass goes on with the next document, and the
failed one keeps its old chunks (if it had any) and is tried again on the next pass.

The store (`.cache/index/`, not in git):
    manifest.json        doc_id -> {path, fingerprint, chunk ids}
    chunks/<doc_id>.json the chunks of one document, the context of each and their vectors
    dead-letter.json     the documents that failed in the last pass, with the error

    uv run python -m lab.rag.ingest
    uv run python -m lab.rag.ingest --flaky 3      # the first 3 embedding calls fail with a rate limit
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

from .chunk import CHUNK_SIZE, OVERLAP, Chunk, chunk_document
from .contextualize import PrefixContextualizer, contextualize
from .crack import Document, crack
from .embed import Embedder, Tokenizer
from .search import SearchIndex

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "generated"
STORE = ROOT / ".cache" / "index"

BATCH = 16  # chunks per embedding call
ATTEMPTS = 4  # tries per call, the first one included
BASE_DELAY = 0.5  # seconds; the longest wait before try n is BASE_DELAY * 2 ** (n - 1)


# ---------- retries ----------

class RetryableError(Exception):
    """An error that may pass if we wait: the service said "too many requests" (429) or did not answer."""


class RateLimited(RetryableError):
    """HTTP 429 Too Many Requests."""


RETRYABLE = (RetryableError, TimeoutError)


def with_retry[T](call: Callable[[], T], attempts: int = ATTEMPTS, base: float = BASE_DELAY,
               sleep: Callable[[float], None] = time.sleep, jitter: Callable[[], float] = random.random,
               on_retry: Callable[[int, Exception, float], None] | None = None) -> T:
    """Call `call()`. On a retryable error wait and try again, at most `attempts` times in all.

    The wait before try n+1 is a random number between 0 and base * 2 ** (n - 1): 0-0.5 s, 0-1 s, 0-2 s...
    """
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except RETRYABLE as error:
            if attempt == attempts:
                raise  # out of attempts: the caller decides (here: dead-letter list)
            delay = base * 2 ** (attempt - 1) * jitter()
            if on_retry:
                on_retry(attempt, error, delay)
            sleep(delay)
    raise AssertionError("not reached")


class FlakyEmbedder:
    """TEST FAKE: wraps a real embedder. The first `fail_first` calls of embed_documents fail with 429."""

    def __init__(self, inner: Embedder, fail_first: int):
        self.inner, self.fail_first, self.calls = inner, fail_first, 0

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        self.calls += 1
        if self.calls <= self.fail_first:
            raise RateLimited(f"429 Too Many Requests (call {self.calls})")
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self.inner.embed_query(text)


# ---------- one pass ----------

@dataclass
class Counters:
    files_seen: int = 0
    new: int = 0
    changed: int = 0
    unchanged_skipped: int = 0
    deleted: int = 0
    chunks_written: int = 0
    chunks_removed: int = 0
    embedding_calls: int = 0
    retries: int = 0
    failed_documents: int = 0
    seconds: float = 0.0
    dead_letter: list[dict] = field(default_factory=list)


CONTEXT = "prefix"  # what the search reads in front of a chunk (contextualize.PrefixContextualizer)


def fingerprint(path: Path, row: dict, size: int, overlap: int) -> str:
    """`row`: the document's line in manifest.jsonl. Its title and path are in the context of every chunk."""
    digest = hashlib.sha256(path.read_bytes())
    digest.update(json.dumps([row["acl"], row["title"], row["path"], size, overlap, CONTEXT],
                             sort_keys=True).encode())
    return digest.hexdigest()


def embed_in_batches(texts: list[str], embedder: Embedder, counters: Counters, batch: int,
                     sleep: Callable[[float], None], attempts: int) -> np.ndarray:
    def count_retry(attempt: int, error: Exception, delay: float) -> None:
        counters.retries += 1
        print(f"  retry {attempt}: {error}; wait {delay:.2f} s", file=sys.stderr)

    rows = []
    for start in range(0, len(texts), batch):
        part = texts[start:start + batch]

        def one_call(part: list[str] = part) -> np.ndarray:  # bind this batch, not the loop's last one
            counters.embedding_calls += 1
            return embedder.embed_documents(part)

        rows.extend(with_retry(one_call, attempts=attempts, sleep=sleep, on_retry=count_retry))
    return np.array(rows)


def run_pass(data_dir: Path, store: Path, tokenizer: Tokenizer, embedder: Embedder,
             size: int = CHUNK_SIZE, overlap: int = OVERLAP, batch: int = BATCH, attempts: int = ATTEMPTS,
             sleep: Callable[[float], None] = time.sleep) -> Counters:
    started = time.perf_counter()
    counters = Counters()
    (store / "chunks").mkdir(parents=True, exist_ok=True)
    old = read_manifest(store)
    new: dict[str, dict] = {}

    for row in source_rows(data_dir):
        path = data_dir / row["path"]
        counters.files_seen += 1
        doc_id, before = row["id"], old.get(row["id"])
        now = fingerprint(path, row, size, overlap)
        if before and before["fingerprint"] == now:
            counters.unchanged_skipped += 1
            new[doc_id] = before
            continue
        try:
            doc = Document(doc_id, row["title"], row["path"], tuple(row["acl"]["groups"]),
                           tuple(row["acl"]["users"]), crack(path))
            chunks = chunk_document(doc, tokenizer, size, overlap)
            indexed = contextualize(chunks, {doc_id: doc}, PrefixContextualizer())
            vectors = embed_in_batches([c.text for c in indexed], embedder, counters, batch, sleep, attempts)
        except Exception as error:  # noqa: BLE001 - out of retries, or not retryable at all: park it, go on
            counters.failed_documents += 1
            counters.dead_letter.append({"doc_id": doc_id, "path": row["path"], "error": repr(error)})
            if before:
                new[doc_id] = before  # keep serving the old version
            continue
        write_chunks(store, doc_id, chunks, indexed, vectors)
        ids = [c.chunk_id for c in chunks]
        counters.chunks_written += len(ids)
        counters.chunks_removed += len(set(before["chunks"]) - set(ids)) if before else 0
        counters.changed += before is not None
        counters.new += before is None
        new[doc_id] = {"path": row["path"], "fingerprint": now, "chunks": ids}

    for doc_id in old.keys() - new.keys():  # gone from the source: remove every chunk it had
        counters.deleted += 1
        counters.chunks_removed += len(old[doc_id]["chunks"])
        (store / "chunks" / f"{doc_id}.json").unlink(missing_ok=True)

    # SIMPLIFICATION: the manifest is written once, at the end. A crash in the middle means the next pass
    # does the same work again. That is safe because writing a document's chunks twice gives the same result.
    (store / "manifest.json").write_text(json.dumps(new, indent=1), encoding="utf-8")
    (store / "dead-letter.json").write_text(json.dumps(counters.dead_letter, indent=1), encoding="utf-8")
    counters.seconds = round(time.perf_counter() - started, 2)
    return counters


def source_rows(data_dir: Path) -> list[dict]:
    """Every document of the source that still has its file. SIMPLIFICATION: the list and the rights come
    from manifest.jsonl (see crack.py); a real connector asks SharePoint or the mail server for changes."""
    rows = [json.loads(line) for line in (data_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    return [row for row in rows if (data_dir / row["path"]).exists()]


# ---------- the store on disk ----------

def read_manifest(store: Path) -> dict[str, dict]:
    path = store / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_chunks(store: Path, doc_id: str, chunks: list[Chunk], indexed: list[Chunk], vectors: np.ndarray) -> None:
    rows = [{**asdict(c), "context": i.text.removesuffix(c.text), "vector": [float(x) for x in v]}
            for c, i, v in zip(chunks, indexed, vectors)]
    (store / "chunks" / f"{doc_id}.json").write_text(json.dumps(rows), encoding="utf-8")


def load_chunks(store: Path) -> tuple[list[Chunk], list[Chunk], np.ndarray]:
    """Every stored chunk as it is, the same chunk as the search reads it (with context), and its vector, in
    manifest order (the order of manifest.jsonl)."""
    chunks, indexed, vectors = [], [], []
    for doc_id in read_manifest(store):
        for row in json.loads((store / "chunks" / f"{doc_id}.json").read_text(encoding="utf-8")):
            vectors.append(row.pop("vector"))
            context = row.pop("context", "")  # "": stored before decision 0016
            chunks.append(Chunk(**{**row, "group_ids": tuple(row["group_ids"]), "user_ids": tuple(row["user_ids"])}))
            indexed.append(replace(chunks[-1], text=context + chunks[-1].text))
    return chunks, indexed, np.array(vectors)


def load_index(store: Path, embedder: Embedder) -> SearchIndex:
    """The in-memory SearchIndex, built from stored vectors: no embedding of the chunks."""
    chunks, indexed, vectors = load_chunks(store)
    return SearchIndex(chunks, embedder, vectors, indexed=indexed)


def open_index(data_dir: Path = DATA, store: Path = STORE, model=None) -> SearchIndex:
    """What every command uses: one incremental pass (quick when nothing changed), then load the store.
    `model`: a LocalModel that is already loaded (it is the tokenizer and the embedder). None: load one."""
    from .embed import LocalModel

    model = model or LocalModel()
    counters = run_pass(data_dir, store, model, model)
    if counters.dead_letter:
        print(f"warning: {counters.failed_documents} documents failed; see {store / 'dead-letter.json'}",
              file=sys.stderr)
    return load_index(store, model)


def main() -> None:
    from .embed import LocalModel

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--store", type=Path, default=STORE)
    ap.add_argument("--flaky", type=int, default=0, help="the first N embedding calls fail with 429")
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--attempts", type=int, default=ATTEMPTS)
    args = ap.parse_args()

    model = LocalModel()
    embedder = FlakyEmbedder(model, args.flaky) if args.flaky else model
    counters = run_pass(args.data, args.store, model, embedder, batch=args.batch, attempts=args.attempts)
    for name, value in asdict(counters).items():
        if name != "dead_letter":
            print(f"{name:18} {value}")
    for item in counters.dead_letter:
        print(f"dead letter: {item['doc_id']}: {item['error']}")


if __name__ == "__main__":
    main()
