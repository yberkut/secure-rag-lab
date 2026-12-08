"""Things many tests share: the made-up data, a fake tokenizer, the real local model."""

from __future__ import annotations

import re

import pytest

from lab.datagen.__main__ import generate


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    """A fresh copy of the made-up data. Same seed, same data."""
    out = tmp_path_factory.mktemp("data")
    generate(out, golden_path=None)
    return out


class WordTokenizer:
    """TEST FAKE: one token per word. Tests of the chunking arithmetic do not need the real model."""

    def spans(self, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in re.finditer(r"\S+", text)]


@pytest.fixture
def word_tokenizer():
    return WordTokenizer()


@pytest.fixture(scope="session")
def local_model():
    """The real embedding model. The first run downloads it into .cache/ (about 70 MB)."""
    from lab.rag.embed import LocalModel

    return LocalModel()
