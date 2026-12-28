"""Text that must never appear in a log."""

from typing import Self, override

from phobos.models.basics import base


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

    @classmethod
    def from_token(cls, token: str | Self) -> Self:
        """Takes a bot's token, as text or hidden already.

        Raises:
            ValueError: This cannot be a token. Discord would only say
                that it is wrong.
        """
        text = token.reveal() if isinstance(token, Secret) else token
        if problem := _find_problem(text):
            # Some tools print the variables of a function that failed.
            del token, text
            raise ValueError(problem)
        return cls(text)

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


def _find_problem(token: object) -> str:
    """Says why this cannot be a token, and does not show it."""
    text = token or ""
    if not isinstance(text, str):
        kind = type(text).__name__
        return f"The token must be a text, but this is {kind}." + (
            " Write token.decode()." if isinstance(text, bytes) else ""
        )
    if text and text.isprintable() and " " not in text:
        return ""
    return (
        "The token is missing, or it has a space or a line break in it. "
        "Check DISCORD_TOKEN."
    )
