"""Keyword search by hand: an inverted index and the BM25 score.

The formula is the one in Apache Lucene's BM25Similarity (see RESOURCES.md):

    score(term, chunk) = idf * tf / (tf + k1 * (1 - b + b * length / average_length))
    idf                = ln(1 + (N - df + 0.5) / (df + 0.5))

    tf      how many times the term is in this chunk
    df      how many chunks have the term
    N       how many chunks there are
    length  how many terms this chunk has

Three ideas (lesson E01):
    1. A rare word weighs more: small df gives a big idf.
    2. A repeat helps, but with saturation: tf / (tf + something) grows, but never passes 1.
    3. A long chunk pays a little: a big length makes the "something" bigger.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .allowed import Allowed, as_check
from .chunk import Chunk

K1 = 1.2  # how fast repeats saturate (Lucene default)
B = 0.75  # how much the length counts: 0 = not at all, 1 = fully (Lucene default)


def terms(text: str) -> list[str]:
    """Cut text into the words the index knows. These are NOT the tokens of the embedding model.

    SIMPLIFICATION: lower case, then runs of letters and digits. A real engine (Lucene) has an analyzer
    here: it can also drop stop words and bring "invested" and "investing" to one stem.
    """
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = K1, b: float = B):
        self.k1, self.b = k1, b
        self.chunk_ids = [c.chunk_id for c in chunks]
        self.lengths = []  # chunk number -> how many terms it has
        # The inverted index, like the index at the back of a book:
        # term -> {chunk number: how many times the term is in that chunk}
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)
        for number, chunk in enumerate(chunks):
            counts = Counter(terms(chunk.text))
            self.lengths.append(sum(counts.values()))
            for term, tf in counts.items():
                self.postings[term][number] = tf
        self.average_length = sum(self.lengths) / len(self.lengths) if chunks else 0.0

    def idf(self, term: str) -> float:
        return idf(len(self.chunk_ids), len(self.postings.get(term, {})))

    def search(self, query: str, k: int = 10, allowed: Allowed = None) -> list[tuple[str, float]]:
        """The k best chunks as (chunk_id, score), the best first. Only chunks with a query word get a score.

        `allowed` is a pre-filter (see allowed.py): a forbidden chunk gets no score. The statistics (N, df and
        the average length) also count only the allowed chunks. Otherwise a secret document changes the
        scores of the others, and a user could notice that it exists (tests/test_answer.py found this).
        With allowed=None this is plain BM25 over every chunk.
        """
        may_enter = as_check(allowed)
        visible = [number for number, chunk_id in enumerate(self.chunk_ids) if may_enter(chunk_id)]
        if not visible:
            return []
        average_length = sum(self.lengths[number] for number in visible) / len(visible)
        scores: dict[int, float] = defaultdict(float)
        for term in terms(query):
            postings = {n: tf for n, tf in self.postings.get(term, {}).items() if may_enter(self.chunk_ids[n])}
            term_idf = idf(len(visible), len(postings))
            for number, tf in postings.items():
                length_part = 1 - self.b + self.b * self.lengths[number] / average_length
                scores[number] += term_idf * tf / (tf + self.k1 * length_part)
        best = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:k]
        return [(self.chunk_ids[number], score) for number, score in best]


def idf(n: int, df: int) -> float:
    """n chunks in all, df of them have the term."""
    return math.log(1 + (n - df + 0.5) / (df + 0.5))
