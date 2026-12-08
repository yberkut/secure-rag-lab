"""Which chunks a search may look at: the shape of a PRE-filter.

A search takes an optional `allowed`:
    None                    every chunk may enter the ranking (no filter)
    a set of chunk ids      only these chunks may enter the ranking
    a function id -> bool   the chunk may enter the ranking when the function says True

The search asks `check(chunk_id)` BEFORE it scores a chunk. A forbidden chunk gets no score and no place,
so it can never push an allowed chunk out of the top k. That is the difference from a post-filter.
"""

from __future__ import annotations

from collections.abc import Callable

Allowed = set[str] | frozenset[str] | Callable[[str], bool] | None


def as_check(allowed: Allowed) -> Callable[[str], bool]:
    """Turn any form of `allowed` into one function: chunk id -> may it enter the ranking?"""
    if allowed is None:
        return lambda chunk_id: True
    if isinstance(allowed, (set, frozenset)):
        return allowed.__contains__
    return allowed
