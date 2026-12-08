"""Keep the document's context on every chunk (lesson 06).

A chunk from the middle of a long document often does not say what it belongs to: "Gross margin was
58 percent last year." Which company? Which year? The search cannot know.

The fix: before indexing, put a short context in front of the chunk text:

    text for the index (embedding model and BM25) = context + blank line + chunk text
    text for the user and for the LLM             = the chunk text, unchanged

Two ways to make the context:

    prefix    free, no model: document title, source, and section heading if the chunker knows it.
    LLM       as in Anthropic's "Contextual Retrieval" (2024): an LLM reads the whole document and the
              chunk and writes 50-100 tokens of context. Here only a TEST FAKE plays the LLM; it counts the
              tokens a real call would use, so cost.py can estimate the price without calling a model.

Watch the limit: the model reads 510 tokens of our text. A 510-token chunk plus 20 tokens of context is
530: the model cuts the last 20 tokens without a warning (BM25 still sees them). So with context, use a
smaller chunk size, or accept the loss.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Protocol

from .chunk import Chunk
from .crack import Document
from .embed import Tokenizer

# The words are Anthropic's, from https://www.anthropic.com/engineering/contextual-retrieval (read
# 2026-12-04). The line breaks here may differ from the post.
CONTEXT_PROMPT = """<document>
{whole_document}
</document>
Here is the chunk we want to situate within the whole document
<chunk>
{chunk_content}
</chunk>
Please give a short succinct context to situate this chunk within the overall document for the purposes \
of improving search retrieval of the chunk. Answer only with the succinct context and nothing else."""


class Contextualizer(Protocol):
    def context(self, doc: Document, chunk: Chunk) -> str:
        """A short text that says where this chunk sits in its document."""


def source_of(doc: Document) -> str:
    """'sharepoint/policies/travel-policy-2026.pdf' -> 'sharepoint/policies'."""
    return str(PurePosixPath(doc.path).parent)


class PrefixContextualizer:
    """Free: no model. Title, source, and the section heading if the chunker knows it."""

    def context(self, doc: Document, chunk: Chunk) -> str:
        lines = [f"Document: {doc.title}", f"Source: {source_of(doc)}"]
        if chunk.section:
            lines.append(f"Section: {chunk.section}")
        return "\n".join(lines)


@dataclass(frozen=True)
class Usage:
    input_tokens: int  # the whole document + the chunk + the instruction
    output_tokens: int  # the context the model writes


class FakeContextualizer:
    """TEST FAKE: plays the LLM, with no model and no API key. Deterministic: the "context" is the title and
    the first full sentence of the document. It records the tokens a real call would use (counted with OUR
    tokenizer; a real LLM has its own tokenizer, so its counts differ)."""

    def __init__(self, tokenizer: Tokenizer):
        self.tokenizer = tokenizer
        self.calls: list[Usage] = []

    def context(self, doc: Document, chunk: Chunk) -> str:
        prompt = CONTEXT_PROMPT.format(whole_document=doc.text, chunk_content=chunk.text)
        answer = f"From {doc.title}. {first_sentence(doc.text)}"
        self.calls.append(Usage(len(self.tokenizer.spans(prompt)), len(self.tokenizer.spans(answer))))
        return answer


def first_sentence(text: str) -> str:
    """The first line after the title that ends with a full stop."""
    return next((line for line in text.split("\n")[1:] if line.endswith(".")), "")


def contextualize(chunks: list[Chunk], docs: dict[str, Document], contextualizer: Contextualizer) -> list[Chunk]:
    """Copies of the chunks for the INDEX: same chunk_id, text = context + blank line + original text.
    Keep the originals to show the user: look them up by chunk_id."""
    return [replace(c, text=f"{contextualizer.context(docs[c.doc_id], c)}\n\n{c.text}") for c in chunks]
