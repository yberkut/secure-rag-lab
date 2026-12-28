"""Look at each step of the pipeline. Nothing here changes data; it only prints.

    uv run python -m lab.rag.show formats                       documents per source and file type
    uv run python -m lab.rag.show crack <path or doc id>        the plain text after cracking
                                                                (a file path outside the corpus works too)
    uv run python -m lab.rag.show tokens "<text>"               the tokens of the embedding model
    uv run python -m lab.rag.show chunks <doc>                  where the chunks start and end
    uv run python -m lab.rag.show similar "<text>" "<text>"     cosine of every pair of texts
    uv run python -m lab.rag.show search "<question>"           the top k chunks, with scores

Most commands take --chunker fixed|structure, --chunk-size N, --overlap N, --context none|prefix|fake-llm.
crack and chunks take --no-tables: read as before decision 0010 (Word: paragraphs only; PDF: plain text).
Vectors are cached in .cache/vectors (cache.py): the first search embeds everything (about 25 s), later
runs are fast.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path, PurePosixPath

from .cache import CachedEmbedder
from .chunk import CHUNK_SIZE, CHUNKERS, OVERLAP
from .crack import Document, load_documents, load_file
from .embed import MODEL_NAME, LocalModel
from .expand import expand
from .pipeline import CONTEXTS, DATA, SERVED, IndexConfig, build
from .rights import NO_FILTER
from .search import DEPTH
from .vector import cosine


def one_line(text: str, width: int) -> str:
    return text.replace("\n", " / ")[:width]


def pick(name: str, data: Path, tables: bool) -> Document:
    """A file on disk (for example data/tables-demo/portfolio-review.pdf), or a document of the corpus."""
    if Path(name).is_file():
        return load_file(Path(name), tables)
    return find(load_documents(data, tables), name)


def find(docs: list[Document], name: str) -> Document:
    """By doc id, or by path relative to the data folder (either slash)."""
    name = name.replace("\\", "/")
    for d in docs:
        if name in (d.doc_id, d.path):
            return d
    raise SystemExit(f"no document '{name}'. Try: uv run python -m lab.rag.show formats")


def formats(docs: list[Document], model: LocalModel) -> None:
    rows: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])  # docs, characters, tokens
    for d in docs:
        path = PurePosixPath(d.path)
        row = rows[(path.parts[0], path.suffix)]
        row[0] += 1
        row[1] += len(d.text)
        row[2] += len(model.spans(d.text))
    print(f"{'source':12} {'type':6} {'docs':>5} {'characters':>11} {'tokens':>8} {'tokens/doc':>10}")
    for (source, suffix), (n, chars, tokens) in sorted(rows.items()):
        print(f"{source:12} {suffix:6} {n:>5} {chars:>11,} {tokens:>8,} {tokens // n:>10,}")
    n, chars, tokens = (sum(r[i] for r in rows.values()) for i in range(3))
    print(f"{'total':12} {'':6} {n:>5} {chars:>11,} {tokens:>8,} {tokens // n:>10,}")
    longest = sorted(docs, key=lambda d: -len(model.spans(d.text)))[:8]
    print("\nlongest documents (tokens): " + ", ".join(f"{d.doc_id} {len(model.spans(d.text)):,}" for d in longest))


def crack(doc: Document, lines: int, units: bool) -> None:
    print(f"{doc.doc_id}  |  {doc.title}  |  {doc.path}  |  {len(doc.text):,} characters, "
          f"{len(doc.units)} units\n")
    if units:
        for number, unit in enumerate(doc.units):
            mark = " (repeat)" if unit.repeat else ""
            print(f"unit {number:3}  section={unit.section!r}{mark}  {one_line(unit.text, 70)}")
        return
    text = doc.text.split("\n")
    print("\n".join(text[:lines]))
    if len(text) > lines:
        print(f"... ({len(text) - lines} more lines)")


def tokens(text: str, model: LocalModel) -> None:
    pieces = [text[a:b] for a, b in model.spans(text)]
    print(f"{len(text.split())} words -> {len(pieces)} tokens (model {MODEL_NAME}, without [CLS] and [SEP])")
    print(" | ".join(pieces))


def chunks(doc: Document, model: LocalModel, chunker: str, size: int, overlap: int) -> None:
    found = CHUNKERS[chunker](doc, model, size, overlap)
    print(f"{doc.doc_id}: {len(model.spans(doc.text)):,} tokens -> {len(found)} chunks "
          f"({chunker}, size {size}, overlap {overlap})\n")
    for c in found:
        section = f"  section: {c.section}" if c.section else ""
        print(f"#{c.chunk_id.split('#')[1]}  {len(model.spans(c.text)):>4} tokens{section}")
        print(f"   starts: {one_line(c.text[:60], 60)}")
        print(f"   ends:   {one_line(c.text[-60:], 60)}")


def similar(texts: list[str], model: LocalModel) -> None:
    vectors = model.embed_documents(texts)
    for number, text in enumerate(texts, start=1):
        print(f"T{number}: {text}")
    print("\ncosine " + "".join(f"{f'T{n}':>7}" for n in range(1, len(texts) + 1)))
    for number, a in enumerate(vectors, start=1):
        print(f"{f'T{number}':6} " + "".join(f"{cosine(a, b):>7.3f}" for b in vectors))


def search(question: str, args, docs: list[Document], model: LocalModel) -> None:
    embedder = CachedEmbedder(model, MODEL_NAME)
    pipe = build(docs, model, embedder, IndexConfig(args.chunker, args.chunk_size, args.overlap, args.context))
    hits = getattr(pipe.index, args.mode)(question, NO_FILTER, args.k)  # a look inside the search: no user, every chunk
    print(f"{len(pipe.chunks)} chunks ({args.chunker}, size {args.chunk_size}, overlap {args.overlap}, "
          f"context {args.context}). Mode {args.mode}, top {args.k}. Embedded now: {embedder.misses} texts.\n")
    keyword = [chunk_id for chunk_id, _ in pipe.index.keyword(question, NO_FILTER, DEPTH)]
    vector = [chunk_id for chunk_id, _ in pipe.index.vector(question, NO_FILTER, DEPTH)]
    for place, (chunk_id, score) in enumerate(hits, start=1):
        chunk = pipe.chunks[chunk_id]  # the original text, without the context
        places = ""
        if args.mode == "hybrid":
            k = keyword.index(chunk_id) + 1 if chunk_id in keyword else "-"
            v = vector.index(chunk_id) + 1 if chunk_id in vector else "-"
            places = f"  keyword #{k}, vector #{v}"
        section = f" | {chunk.section}" if chunk.section else ""
        print(f"{place}. {score:.4f}  {chunk_id}{places}")
        print(f"   {chunk.title}{section}")
        print(f"   {one_line(chunk.text, 110)}")
    if args.neighbours:
        print(f"\nWith {args.neighbours} neighbour chunk(s) on each side (expand.py):")
        for e in expand(hits, list(pipe.chunks.values()), args.neighbours):
            print(f"  {e.chunk_id} -> {', '.join(e.chunk_ids)}  ({len(model.spans(e.text))} tokens)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["formats", "crack", "tokens", "chunks", "similar", "search"])
    ap.add_argument("args", nargs="*", help="a document, a text, or a question")
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--lines", type=int, default=40, help="crack: how many lines to print")
    ap.add_argument("--units", action="store_true", help="crack: print the units, not the text")
    ap.add_argument("--no-tables", action="store_true",
                    help="crack, chunks: read as before decision 0010 (Word: paragraphs only; PDF: plain text)")
    ap.add_argument("--chunker", choices=list(CHUNKERS), default="fixed")
    ap.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=OVERLAP)
    ap.add_argument("--context", choices=CONTEXTS, default=SERVED.context, help="default: as in the served index")
    ap.add_argument("--mode", choices=["keyword", "vector", "hybrid"], default="hybrid")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--neighbours", type=int, default=0, help="search: add N neighbour chunks to each hit")
    args = ap.parse_args()
    if not 0 <= args.overlap < args.chunk_size:
        raise SystemExit(f"--overlap must be smaller than --chunk-size (now {args.overlap} and {args.chunk_size})")

    model = LocalModel()
    if args.command == "tokens":
        return tokens(" ".join(args.args), model)
    if args.command == "similar":
        return similar(args.args, model)
    if args.command == "crack":
        return crack(pick(args.args[0], args.data, not args.no_tables), args.lines, args.units)
    if args.command == "chunks":
        return chunks(pick(args.args[0], args.data, not args.no_tables), model, args.chunker, args.chunk_size,
                      args.overlap)
    docs = load_documents(args.data)
    if args.command == "formats":
        formats(docs, model)
    elif args.command == "search":
        search(" ".join(args.args), args, docs, model)


if __name__ == "__main__":
    main()
