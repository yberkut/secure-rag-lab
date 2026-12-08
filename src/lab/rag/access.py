"""Permissions: who may see which chunk, and where the check goes.

Every chunk carries the rights of its document: `group_ids` and `user_ids` (chunk.py). A user may see a
chunk when the user is in one of its groups, or is named in it (a mailbox, a call participant).

The rule (lesson 10): the filter goes into the search query, not into the prompt.
    no filter    rank all chunks. The forbidden ones go to the model: a leak.
    post-filter  rank all chunks, take the top k, THEN drop the forbidden ones.
                 No leak, but forbidden chunks took places in the top k: fewer than k results, maybe zero.
    pre-filter   the search skips forbidden chunks BEFORE the ranking (allowed.py).
                 No leak, and the top k is filled with the best chunks the user may see.

    uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from lab.datagen.world import PEOPLE_BY_ID, groups_of

from .chunk import Chunk
from .search import SearchIndex

MODES = ("keyword", "vector", "hybrid")


@dataclass(frozen=True)
class User:
    id: str
    groups: frozenset[str]


def user(user_id: str) -> User:
    """SIMPLIFICATION: the groups come from the made-up world (world.py). A real system reads them from
    the user's token or asks the identity provider. The code here must not trust a name typed in a chat."""
    if user_id not in PEOPLE_BY_ID:
        raise ValueError(f"unknown user: {user_id}")
    return User(user_id, frozenset(groups_of(user_id)))


def has_right(group_ids: tuple[str, ...] | list[str], user_ids: tuple[str, ...] | list[str], who: User) -> bool:
    """The rule for any object with rights: a chunk, a document, the deal ledger."""
    return bool(who.groups & set(group_ids)) or who.id in user_ids


def can_see(chunk: Chunk, who: User) -> bool:
    return has_right(chunk.group_ids, chunk.user_ids, who)


def allowed_for(index: SearchIndex, who: User) -> set[str]:
    """The ids of every chunk this user may see. This set goes INTO the search (a pre-filter)."""
    return {chunk_id for chunk_id, chunk in index.chunks.items() if can_see(chunk, who)}


def post_filter(index: SearchIndex, hits: list[tuple[str, float]], who: User) -> list[tuple[str, float]]:
    """Drop forbidden chunks AFTER the top k was chosen. Shown here as the wrong way."""
    return [(chunk_id, score) for chunk_id, score in hits if can_see(index.chunks[chunk_id], who)]


def three_ways(index: SearchIndex, question: str, who: User, k: int = 5,
               mode: str = "hybrid") -> dict[str, list[tuple[str, float]]]:
    search = getattr(index, mode)
    top_k = search(question, k)
    return {
        "no filter": top_k,
        "post-filter": post_filter(index, top_k, who),
        "pre-filter": search(question, k, allowed=allowed_for(index, who)),
    }


def main() -> None:
    from .ingest import open_index

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="kim")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--mode", choices=MODES, default="hybrid")
    args = ap.parse_args()

    index = open_index()
    who = user(args.user)
    print(f"{args.user}: groups {sorted(who.groups)}. May see {len(allowed_for(index, who))} "
          f"of {len(index.chunks)} chunks. {args.mode} search, top {args.k}.")
    for way, hits in three_ways(index, args.question, who, args.k, args.mode).items():
        print(f"\n{way}: {len(hits)} of {args.k}")
        for chunk_id, score in hits:
            mark = "ok  " if can_see(index.chunks[chunk_id], who) else "LEAK"
            print(f"  {mark} {score:7.4f}  {chunk_id:28}  {index.chunks[chunk_id].title}")


if __name__ == "__main__":
    main()
