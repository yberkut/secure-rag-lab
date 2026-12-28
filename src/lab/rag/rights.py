"""Who the user is and what they may see: the one rule about rights (decision 0018).

It is a module of its own, below the search, so that the search itself can ask it. access.py shows the rule at work.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from lab.datagen.world import PEOPLE_BY_ID, groups_of

from .chunk import Chunk


@dataclass(frozen=True)
class User:
    id: str
    groups: frozenset[str]


class NoFilter(Enum):
    """The one way to search without rights. It has a loud name so that a reader and a grep find it: only the
    lessons that look inside the search use it (access.py, show.py), never a path that answers a user."""

    NO_FILTER = "no filter"


NO_FILTER = NoFilter.NO_FILTER
Reader = User | NoFilter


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
