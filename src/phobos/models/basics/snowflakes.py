"""Discord's IDs."""

import datetime
from typing import Self, override

from phobos.models.basics import base

_DISCORD_EPOCH = 1_420_070_400_000  # The first moment of 2015, in ms.
_FIRST_MOMENT = datetime.datetime(2015, 1, 1, tzinfo=datetime.UTC)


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
    def from_time(cls, moment: datetime.datetime) -> Self:
        """Returns the first ID that this moment could have.

        Discord can list what is before or after an ID. With this, you
        can ask the same for a time. It counts in milliseconds, as
        `created_at` does. Discord has no IDs from before 2015, so an
        older time gives 0.

        Raises:
            ValueError: The time has no time zone.
        """
        if moment.tzinfo is None:
            raise ValueError(
                "This time has no time zone, so nobody knows which moment "
                "it means. `datetime.datetime.now(datetime.UTC)` has one."
            )
        age = (moment - _FIRST_MOMENT) // datetime.timedelta(milliseconds=1)
        return cls(max(age, 0) << 22)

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


def check_id(value: object) -> int:
    """Returns the number itself, if it can be an ID.

    A text such as `5/messages` could reach another call, and an object
    would go out with all its fields.

    Raises:
        ValueError: This is no number. The error says what to write.
    """
    if isinstance(value, int):
        return value
    name = type(value).__name__
    text = f"An ID must be a number, but this is {name}."
    if isinstance(value, str):
        text = "An ID must be a number, but this is a text. Write int(...)."
    elif hasattr(type(value), "id"):
        text += f" Write {name.lower()}.id."
    raise ValueError(text)
