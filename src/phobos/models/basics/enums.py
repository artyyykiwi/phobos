"""Named values, which Discord may extend at any time.

Flags need no class of their own. `enum.IntFlag` already keeps the bits
that it does not know.
"""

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


class OpenTextEnum(enum.StrEnum):
    """An enum that accepts text it does not know.

    New text gets a name such as `UNKNOWN_poster` and keeps its value.
    Compare with `==`, because a new text is a new object each time.
    """

    @classmethod
    @override
    def _missing_(cls, value: object) -> Self | None:
        if not isinstance(value, str):
            return None
        member = str.__new__(cls, value)
        member._name_ = f"UNKNOWN_{value}"
        member._value_ = value
        return member
