"""Text that must never appear in a log."""

from typing import Self, override

from phobos.models import base


class Secret(base.Custom):
    """A token that never shows itself.

    This is not a `str` on purpose. An f-string would print one.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        """Hides the value."""
        self._value = value

    def reveal(self) -> str:
        """Returns the real token. Never put the result into a text."""
        return self._value

    @override
    def __repr__(self) -> str:
        return "Secret('***')"

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and self._value == other._value

    @override
    def __hash__(self) -> int:
        return hash(self._value)

    @classmethod
    @override
    def from_json(cls, value: object) -> Self:
        if not isinstance(value, str):
            raise ValueError("Expected text")
        return cls(value)

    @override
    def to_json(self) -> str:
        return self._value
