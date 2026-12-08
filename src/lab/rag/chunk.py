"""Chunking: cut a document into pieces the embedding model can read. Sizes are counted in its tokens.

Two ways (lessons E02 and 07):

    fixed      windows of `size` tokens; step = size - overlap. A sentence on the border stays whole in at
               least one chunk. It does not look at the document at all: it cuts a table row or a section
               in the middle.
    structure  take the natural units that cracking gives (a section, a slide, a table row, a speaker
               turn), then pack whole units into a chunk until the next one would not fit. A unit is cut
               only when it alone is bigger than a chunk: first at its lines (paragraphs), and a line
               that is still too big with fixed windows. The rows of a table
               get the title and header row on top of every chunk (xlsx; since decision 0010 also Word and
               PDF tables as Markdown). Text BEFORE the table gets no header; in the chunk where the table
               starts, the header stands right above the first row. Text after the table still gets it
               (we do not track where a table ends), and only one table per document is handled well.
               No overlap between packed chunks:
               the borders are natural ones, and expand.py can add the neighbours after search.
"""

from __future__ import annotations

from dataclasses import dataclass

from .crack import Document, Unit
from .embed import Tokenizer

# The lesson starts at 512 tokens with 25 % overlap (128). Our model reads at most 512 tokens, and it
# spends 2 of them on its own marks ([CLS] at the start, [SEP] at the end). So 510 tokens of our text fit.
CHUNK_SIZE = 510
OVERLAP = 128


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # doc_id + number: the same on every run, so a second pass overwrites, not duplicates
    doc_id: str  # find and delete all chunks of one document
    title: str  # for citations
    group_ids: tuple[str, ...]  # for the permission filter
    user_ids: tuple[str, ...]
    text: str
    section: str = ""  # the heading(s) the text sits under, if the chunker knows them


def windows(text: str, tokenizer: Tokenizer, size: int, overlap: int) -> list[str]:
    """Windows of at most `size` tokens; each next window starts `overlap` tokens before the last one ends.
    A window starts and ends at a whole word: cut "Company" into "Compa" and the model reads other tokens."""
    assert 0 <= overlap < size
    spans = tokenizer.spans(text)

    def word_starts(i: int) -> bool:  # "Varnholt" is 3 tokens: Var | nh | olt. Only "Var" starts a word.
        return i == 0 or i >= len(spans) or spans[i][0] != spans[i - 1][1]

    pieces = []
    start = 0
    while start < len(spans):
        end = min(start + size, len(spans))
        while not word_starts(end) and end - 1 > start:  # do not cut a word in two: "Compa" + "ny"
            end -= 1
        pieces.append(text[spans[start][0]:spans[end - 1][1]])
        if end >= len(spans):  # this window reached the end of the text
            break
        start = max(start + 1, end - overlap)
        while not word_starts(start) and start < end:  # the next window also starts at a word
            start += 1
    return pieces


def make_chunk(doc: Document, number: int, text: str, section: str = "") -> Chunk:
    return Chunk(chunk_id=f"{doc.doc_id}#{number:04d}", doc_id=doc.doc_id, title=doc.title,
                 group_ids=doc.group_ids, user_ids=doc.user_ids, text=text, section=section)


def chunk_document(doc: Document, tokenizer: Tokenizer, size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> list[Chunk]:
    """Fixed-size chunking."""
    return [make_chunk(doc, n, text) for n, text in enumerate(windows(doc.text, tokenizer, size, overlap))]


def chunk_by_structure(doc: Document, tokenizer: Tokenizer, size: int = CHUNK_SIZE,
                       overlap: int = OVERLAP) -> list[Chunk]:
    """Structure-aware chunking: pack whole units; cut a unit only if it alone is too big."""
    units = doc.units or tuple(Unit("", line) for line in doc.text.split("\n"))  # no units known: use lines
    top = "\n".join(u.text for u in units if u.repeat)  # table title and header row, on top of every chunk
    room = size - len(tokenizer.spans(top))  # tokens left for the units themselves
    assert room > 0, "the header row alone does not fit in a chunk"

    start = next((i for i, u in enumerate(units) if u.repeat), len(units))  # where the table's header is
    pieces: list[tuple[str, str, int, bool]] = []  # (section, text, tokens, comes after the header)
    for i, unit in enumerate(units):
        if unit.repeat:
            continue
        # A unit that is too big is split at its lines (paragraphs); a line that is still too big, into windows.
        parts = [unit.text] if len(tokenizer.spans(unit.text)) <= room else unit.text.split("\n")
        for part in parts:
            for text in windows(part, tokenizer, room, min(overlap, room - 1)):
                pieces.append((unit.section, text, len(tokenizer.spans(text)), i > start))

    groups: list[list[tuple[str, str, int, bool]]] = []
    used = room  # forces a new group for the first piece
    for piece in pieces:
        if used + piece[2] > room:  # the next piece does not fit: close this chunk, open a new one
            groups.append([])
            used = 0
        groups[-1].append(piece)
        used += piece[2]

    chunks = []
    for number, group in enumerate(groups):
        texts = [piece[1] for piece in group]
        first = next((n for n, piece in enumerate(group) if piece[3]), None)
        if top and first is not None:  # the header right before the first piece after it (xlsx: on top)
            texts.insert(first, top)
        text = "\n".join(texts)
        sections = "; ".join(dict.fromkeys(piece[0] for piece in group if piece[0]))  # unique, in order
        chunks.append(make_chunk(doc, number, text, sections))
    return chunks


CHUNKERS = {"fixed": chunk_document, "structure": chunk_by_structure}


def chunk_all(docs: list[Document], tokenizer: Tokenizer, chunker: str = "fixed", size: int = CHUNK_SIZE,
              overlap: int = OVERLAP) -> list[Chunk]:
    return [c for doc in docs for c in CHUNKERS[chunker](doc, tokenizer, size, overlap)]
