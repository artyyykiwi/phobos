"""What makes two objects from Discord the same one."""

from __future__ import annotations

from collections.abc import Sequence
import datetime
from typing import override

import msgspec

from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import snowflakes


class Identified(
    connected.Connected, base.Model, frozen=True, kw_only=True, eq=False
):
    """The base of `Unique`, without a time.

    Only something that has a field `created_at` of its own extends this
    one. A field can be None, and `Unique.created_at` never is.
    """

    id: snowflakes.Snowflake

    # msgspec has a `!=` of its own, which would not ask `__eq__`.
    __ne__ = object.__ne__

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Identified):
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


class Unique(Identified, frozen=True, kw_only=True, eq=False):
    """The base of everything that has an ID of its own.

    Two objects are equal when they have the same ID and are the same
    kind of thing. The other fields may differ, because Discord tells
    more in one place than in another. So `event.author == me` works,
    and so does `me in message.mentions`. To see what changed, compare
    the fields. A `Member` is equal to its `User` too, and a `Role` to
    its own ID.
    """

    @property
    def created_at(self) -> datetime.datetime:
        """When Discord made its ID, such as when a person signed up.

        A thread under a message has the ID of the message, so it can be
        younger than this.
        """
        return self.id.created_at


def find_id(thing: object) -> int:
    """Returns the ID of an object, or the ID that somebody gave.

    Raises:
        ValueError: This is neither of them, such as a text.
    """
    return snowflakes.check_id(getattr(thing, "id", thing))


def find_optional_id(
    thing: Unique | int | msgspec.UnsetType | None,
) -> int | msgspec.UnsetType | None:
    """Does the same for something that people may have left out."""
    if thing is None or thing is msgspec.UNSET:
        return thing
    return find_id(thing)


def find_ids(
    things: Sequence[Unique | int] | msgspec.UnsetType | None,
) -> list[int] | msgspec.UnsetType | None:
    """Does the same for a list that people may have left out."""
    if things is None or things is msgspec.UNSET:
        return things
    return [find_id(thing) for thing in things]
