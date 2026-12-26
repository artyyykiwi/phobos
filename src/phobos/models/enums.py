"""Numbers with names, which Discord may extend at any time."""

import enum
from typing import Self, override


class OpenEnum(enum.IntEnum):
    """An enum that accepts numbers it does not know.

    A new number gets a name such as `UNKNOWN_250` and keeps its value.
    Compare with `==`, because a new number is a new object each time.
    """

    @classmethod
    @override
    def _missing_(cls, value: object) -> Self | None:
        if not isinstance(value, int):
            return None
        member = int.__new__(cls, value)
        member._name_ = f"UNKNOWN_{value}"
        member._value_ = value
        return member
