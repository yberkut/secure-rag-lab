"""Permissions: who may see which chunk, and where the check goes.

Every chunk carries the rights of its document: `group_ids` and `user_ids` (chunk.py). A user may see a
chunk when the user is in one of its groups, or is named in it (a mailbox, a call participant).

The rule (lesson 10): the filter goes into the search query, not into the prompt.
    no filter    rank all chunks. The forbidden ones go to the model: a leak.
    post-filter  rank all chunks, take the top k, THEN drop the forbidden ones.
                 No leak, but forbidden chunks took places in the top k: fewer than k results, maybe zero.
    pre-filter   the search skips forbidden chunks BEFORE the ranking (allowed.py).
                 No leak, and the top k is filled with the best chunks the user may see.

SearchIndex does the pre-filter by itself: every search takes the user (decision 0018, rights.py). The two wrong ways
below need NO_FILTER, and that is why they look strange in the code.

    uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim
"""

from __future__ import annotations

import argparse

from .rights import NO_FILTER, User, can_see, user
from .search import SearchIndex

MODES = ("keyword", "vector", "hybrid")


def post_filter(index: SearchIndex, hits: list[tuple[str, float]], who: User) -> list[tuple[str, float]]:
    """Drop forbidden chunks AFTER the top k was chosen. Shown here as the wrong way."""
    return [(chunk_id, score) for chunk_id, score in hits if can_see(index.chunks[chunk_id], who)]


def three_ways(index: SearchIndex, question: str, who: User, k: int = 5,
               mode: str = "hybrid") -> dict[str, list[tuple[str, float]]]:
    search = getattr(index, mode)
    top_k = search(question, NO_FILTER, k)
    return {
        "no filter": top_k,
        "post-filter": post_filter(index, top_k, who),
        "pre-filter": search(question, who, k),
    }


def main() -> None:
    from .corpus import open_corpus

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="kim")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--mode", choices=MODES, default="hybrid")
    args = ap.parse_args()

    index = open_corpus().index
    who = user(args.user)
    print(f"{args.user}: groups {sorted(who.groups)}. May see {len(index.visible_to(who))} "
          f"of {len(index.chunks)} chunks. {args.mode} search, top {args.k}.")
    for way, hits in three_ways(index, args.question, who, args.k, args.mode).items():
        print(f"\n{way}: {len(hits)} of {args.k}")
        for chunk_id, score in hits:
            mark = "ok  " if can_see(index.chunks[chunk_id], who) else "LEAK"
            print(f"  {mark} {score:7.4f}  {chunk_id:28}  {index.chunks[chunk_id].title}")


if __name__ == "__main__":
    main()
