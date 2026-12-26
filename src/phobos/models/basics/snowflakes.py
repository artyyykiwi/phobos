"""Discord's IDs."""

import datetime
from typing import Self, override

from phobos.models.basics import base

_DISCORD_EPOCH = 1_420_070_400_000  # The first moment of 2015, in ms.


class Snowflake(int, base.Custom):
    """An ID. It is a number that also knows when it was made."""

    __slots__ = ()

    @property
    def created_at(self) -> datetime.datetime:
        """When Discord made this ID."""
        return datetime.datetime.fromtimestamp(
            ((self >> 22) + _DISCORD_EPOCH) / 1000, datetime.UTC
        )

    @classmethod
    @override
    def from_json(cls, value: object) -> Self:
        if isinstance(value, str | int) and not isinstance(value, bool):
            try:
                return cls(value)
            except ValueError:
                pass  # The original error would show the value.
        raise ValueError("Expected an ID")

    @override
    def to_json(self) -> str:
        return str(int(self))
