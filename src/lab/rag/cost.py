"""A napkin estimate of what indexing costs (lesson 11): embedding, LLM context per chunk, index size, time.

    uv run python -m lab.rag.cost                              # our corpus as it is
    uv run python -m lab.rag.cost --scale-docs 100000          # scaled to 100,000 documents
    uv run python -m lab.rag.cost --chunk-size 256 --overlap 64 --embed-tokens-per-minute 1000000
    uv run python -m lab.rag.cost --large                      # the large corpus (decision 0011)

It measures OUR corpus (documents, tokens, chunks), then scales it. Every line prints its formula, so the
numbers can be checked on paper. Every price and limit is a flag. A default is set only where the official
page was read on 2026-12-04; the source is printed next to it. Read the page again before you trust it.

Assumptions (said again in the output):
    - Scaling is linear: 10 times the documents = 10 times the tokens and chunks. Real corpora are not uniform.
    - Tokens are counted with OUR model's tokenizer (bge-small). An LLM or a paid embedding model has its own
      tokenizer and gives other counts.
    - Contextualization (contextualize.py): one LLM call per chunk; input = whole document + chunk +
      instruction; output = the context. With prompt caching the document is written to the cache on the
      first chunk and read from it for every next chunk of that document, but only if it is long enough to
      be cached at all (--cache-min-tokens).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .chunk import CHUNK_SIZE, CHUNKERS, OVERLAP, chunk_all
from .contextualize import CONTEXT_PROMPT
from .crack import Document, load_documents
from .embed import LocalModel, Tokenizer
from .pipeline import DATA, DATA_LARGE

PRICES = "https://platform.claude.com/docs/en/about-claude/pricing (read 2026-12-04, Claude Haiku 5.5, prompts up to 100,000 tokens)"
CACHING = "https://platform.claude.com/docs/en/build-with-claude/prompt-caching (read 2026-12-04, Claude Haiku 5.5)"
EMBED_PRICES = "https://developers.openai.com/api/docs/pricing (read 2026-12-04, text-embedding-3-small)"
CONTEXT_SIZE = "https://www.anthropic.com/engineering/contextual-retrieval: 'usually 50-100 tokens'"

# Defaults, each from the page above it. Per million tokens, USD.
EMBED_PRICE = 0.02  # EMBED_PRICES
LLM_INPUT, LLM_CACHE_WRITE, LLM_CACHE_READ, LLM_OUTPUT = 0.10, 0.125, 0.01, 0.50  # PRICES (5-minute cache write)
CACHE_MIN = 512  # CACHING


@dataclass
class Corpus:
    docs: int
    doc_tokens: int
    chunks: int
    chunk_tokens: int  # overlap is counted again in every chunk: that is what the model reads
    calls_input: int  # contextualization without cache: sum over chunks of (document + chunk + instruction)
    cache_writes: int  # with cache: document tokens written once per document (long documents only)
    cache_reads: int  # with cache: document tokens read for every next chunk (long documents only)
    uncached: int  # with cache: the rest of the input (chunk + instruction, and short documents)
    short_docs: int  # documents too short to cache


def measure(docs: list[Document], tokenizer: Tokenizer, chunker: str, size: int, overlap: int,
            cache_min: int) -> Corpus:
    def count(text: str) -> int:
        return len(tokenizer.spans(text))

    instruction = count(CONTEXT_PROMPT.format(whole_document="", chunk_content=""))
    c = Corpus(len(docs), 0, 0, 0, 0, 0, 0, 0, 0)
    for doc in docs:
        doc_tokens = count(doc.text)
        chunk_tokens = [count(chunk.text) for chunk in chunk_all([doc], tokenizer, chunker, size, overlap)]
        c.doc_tokens += doc_tokens
        c.chunks += len(chunk_tokens)
        c.chunk_tokens += sum(chunk_tokens)
        c.calls_input += sum(doc_tokens + t + instruction for t in chunk_tokens)
        rest = sum(t + instruction for t in chunk_tokens)
        if doc_tokens >= cache_min:
            c.cache_writes += doc_tokens  # first chunk: write the document to the cache
            c.cache_reads += doc_tokens * (len(chunk_tokens) - 1)  # every next chunk: read it
            c.uncached += rest
        else:
            c.short_docs += 1
            c.uncached += rest + doc_tokens * len(chunk_tokens)  # too short to cache: full price every time
    return c


def usd(tokens: float, price_per_mtok: float | None) -> str:
    return "price not set" if price_per_mtok is None else f"USD {tokens * price_per_mtok / 1e6:,.2f}"


def report(c: Corpus, args) -> None:
    f = args.scale_docs / c.docs if args.scale_docs else 1.0

    def n(x: float) -> str:  # scale by f and format
        return f"{x * f:,.0f}"

    print(f"OUR corpus: {c.docs} documents, {c.doc_tokens:,} tokens, {c.chunks} chunks "
          f"({args.chunker}, size {args.chunk_size}, overlap {args.overlap}), {c.chunk_tokens:,} chunk tokens.")
    print(f"Scale factor f = {args.scale_docs or c.docs:,} / {c.docs} = {f:,.2f}. ASSUMPTION: linear scaling.\n")

    print("1. Corpus")
    print(f"   documents        = {c.docs} x f                       = {n(c.docs)}")
    print(f"   document tokens  = {c.doc_tokens:,} x f                    = {n(c.doc_tokens)}")
    print(f"   chunks           = {c.chunks} x f                       = {n(c.chunks)}")
    print(f"   chunk tokens     = {c.chunk_tokens:,} x f                    = {n(c.chunk_tokens)}"
          "   (bigger than document tokens: overlap is read twice)")
    print(f"   tokens per chunk = {c.chunk_tokens:,} / {c.chunks}                  = {c.chunk_tokens / c.chunks:,.0f}\n")

    embed_tokens = c.chunk_tokens + (c.chunks * args.context_tokens if args.with_context else 0)
    print("2. Embedding (once; again for every new model)")
    if args.with_context:
        print(f"   tokens = chunk tokens + chunks x {args.context_tokens} context tokens = {n(embed_tokens)}")
    print(f"   cost = {n(embed_tokens)} tokens x {args.embed_price_per_mtok} / 1,000,000 = "
          f"{usd(embed_tokens * f, args.embed_price_per_mtok)}")
    print(f"   price source: {EMBED_PRICES if args.embed_price_per_mtok == EMBED_PRICE else 'your flag'}\n")

    out_tokens = c.chunks * args.context_tokens
    print(f"3. Contextualization: one LLM call per chunk, {args.context_tokens} tokens of context out "
          f"(source: {CONTEXT_SIZE})")
    print(f"   output = chunks x {args.context_tokens} = {n(out_tokens)} tokens x {args.llm_output_price_per_mtok} "
          f"/ 1M = {usd(out_tokens * f, args.llm_output_price_per_mtok)}")
    no_cache_in = usd(c.calls_input * f, args.llm_input_price_per_mtok)
    print(f"   a) no cache: input = sum(document + chunk + instruction) = {n(c.calls_input)} tokens "
          f"x {args.llm_input_price_per_mtok} / 1M = {no_cache_in}")
    print(f"   b) cache:    {c.short_docs} of {c.docs} documents are shorter than {args.cache_min_tokens} tokens: "
          "they cannot be cached and pay full price")
    print(f"                writes = {n(c.cache_writes)} x {args.llm_cache_write_price_per_mtok} / 1M = "
          f"{usd(c.cache_writes * f, args.llm_cache_write_price_per_mtok)}")
    print(f"                reads  = {n(c.cache_reads)} x {args.llm_cache_read_price_per_mtok} / 1M = "
          f"{usd(c.cache_reads * f, args.llm_cache_read_price_per_mtok)}")
    print(f"                rest   = {n(c.uncached)} x {args.llm_input_price_per_mtok} / 1M = "
          f"{usd(c.uncached * f, args.llm_input_price_per_mtok)}")
    prices = (args.llm_input_price_per_mtok, args.llm_cache_write_price_per_mtok,
              args.llm_cache_read_price_per_mtok, args.llm_output_price_per_mtok)
    if None not in prices:
        p_in, p_write, p_read, p_out = prices
        total_a = (c.calls_input * p_in + out_tokens * p_out) * f / 1e6
        total_b = (c.cache_writes * p_write + c.cache_reads * p_read + c.uncached * p_in + out_tokens * p_out) * f / 1e6
        print(f"   total a) no cache: USD {total_a:,.2f}     total b) with cache: USD {total_b:,.2f}")
    default = args.llm_input_price_per_mtok == 0.10
    print(f"   price source: {PRICES if default else 'your flags'}")
    print(f"   cache minimum source: {CACHING if args.cache_min_tokens == 512 else 'your flag'}\n")

    raw = c.chunks * args.dims * 4
    print("4. Index size (vectors only, float32 = 4 bytes per number)")
    print(f"   chunks x dims x 4 x overhead = {n(c.chunks)} x {args.dims} x 4 x {args.index_overhead} = "
          f"{raw * args.index_overhead * f / 1e6:,.1f} MB")
    print("   dims 384 = our model (measured); overhead 1.0 = no graph, no text, no metadata. "
          "An HNSW graph and the stored text add more; we have no source for the factor.\n")

    print("5. Time to embed")
    if args.embed_tokens_per_minute:
        print(f"   {n(embed_tokens)} tokens / {args.embed_tokens_per_minute:,} tokens per minute = "
              f"{embed_tokens * f / args.embed_tokens_per_minute:,.1f} minutes")
    else:
        print("   limit not set: pass --embed-tokens-per-minute (it is in your provider's quota page)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=None, help="default: data/generated (--large: data/generated-large)")
    ap.add_argument("--large", action="store_true", help="measure the large corpus (decision 0011)")
    ap.add_argument("--scale-docs", type=int, default=0, help="scale our corpus to this many documents")
    ap.add_argument("--chunker", choices=list(CHUNKERS), default="fixed")
    ap.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=OVERLAP)
    ap.add_argument("--embed-price-per-mtok", type=float, default=EMBED_PRICE, help=f"USD; default from {EMBED_PRICES}")
    ap.add_argument("--embed-tokens-per-minute", type=int, default=None, help="no default: no source")
    ap.add_argument("--dims", type=int, default=384, help="numbers per vector; 384 = our model, measured")
    ap.add_argument("--index-overhead", type=float, default=1.0, help="1.0 = raw vectors only")
    ap.add_argument("--with-context", action="store_true", help="embed context + chunk (contextual retrieval)")
    ap.add_argument("--context-tokens", type=int, default=100, help=f"output per chunk; {CONTEXT_SIZE}")
    ap.add_argument("--llm-input-price-per-mtok", type=float, default=LLM_INPUT, help=f"USD; {PRICES}")
    ap.add_argument("--llm-output-price-per-mtok", type=float, default=LLM_OUTPUT, help=f"USD; {PRICES}")
    ap.add_argument("--llm-cache-write-price-per-mtok", type=float, default=LLM_CACHE_WRITE, help=f"USD, 5 min; {PRICES}")
    ap.add_argument("--llm-cache-read-price-per-mtok", type=float, default=LLM_CACHE_READ, help=f"USD; {PRICES}")
    ap.add_argument("--cache-min-tokens", type=int, default=CACHE_MIN, help=f"shortest cacheable prompt; {CACHING}")
    args = ap.parse_args()

    args.data = args.data or (DATA_LARGE if args.large else DATA)
    model = LocalModel()
    corpus = measure(load_documents(args.data), model, args.chunker, args.chunk_size, args.overlap,
                     args.cache_min_tokens)
    report(corpus, args)


if __name__ == "__main__":
    main()
