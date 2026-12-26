"""What makes two objects from Discord the same one."""

from __future__ import annotations

from collections.abc import Sequence
from typing import override

import msgspec

from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import snowflakes


class Unique(
    connected.Connected, base.Model, frozen=True, kw_only=True, eq=False
):
    """The base of everything that has an ID of its own.

    Two objects are equal when they have the same ID and are the same
    kind of thing. The other fields may differ, because Discord tells
    more in one place than in another. So `event.author == me` works,
    and so does `me in message.mentions`. To see what changed, compare
    the fields.
    """

    id: snowflakes.Snowflake

    # msgspec has a `!=` of its own, which would not ask `__eq__`.
    __ne__ = object.__ne__

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Unique):
            return NotImplemented
        # A server and its role `@everyone` share an ID, and so do a
        # message and its thread. They are not the same.
        same_kind = isinstance(other, type(self)) or isinstance(
            self, type(other)
        )
        return same_kind and self.id == other.id

    @override
    def __hash__(self) -> int:
        return hash(self.id)


def find_id(thing: Unique | int) -> int:
    """Returns the ID of an object, or the ID that somebody gave."""
    return thing if isinstance(thing, int) else thing.id


def find_ids(
    things: Sequence[Unique | int] | msgspec.UnsetType | None,
) -> list[int] | msgspec.UnsetType | None:
    """Does the same for a list that people may have left out."""
    if things is None or things is msgspec.UNSET:
        return things
    return [find_id(thing) for thing in things]
