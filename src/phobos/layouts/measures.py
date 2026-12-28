"""Compares one value with its limit, and says what does not fit.

Type checkers can miss a mistake. So everything here takes any object,
and a wrong one gets a sentence and no error of Python.
"""

from collections.abc import Iterator, Sized
from typing import Final

from phobos.layouts import places

_WHITE: Final = 0xFFFFFF
"""The largest number that is a color."""


def is_a(value: object, *kinds: type) -> bool:
    """Whether it is what the type hint says."""
    return isinstance(value, kinds)


def strip(text: object) -> object:
    """Removes the spaces at both ends. Discord does not count them."""
    return text.strip() if isinstance(text, str) else text


def count_letters(text: object) -> int:
    """Returns how long a text is. All else has no length."""
    return len(text) if isinstance(text, str) else 0


def measure(what: str, text: object, limit: int) -> Iterator[str]:
    """Names a text that is too long, and what is no text."""
    size = count_letters(text)
    if size > limit:
        yield f"{what}: {size} characters, the limit is {limit}"
    if not isinstance(text, str | None):
        yield f"{what}: {places.explain_kind(text, 'a text')}"


def count(what: str, items: Sized, limit: int) -> Iterator[str]:
    """Names a list with too much in it."""
    if len(items) > limit:
        yield f"{what}: {len(items)}, the limit is {limit}"


def need(what: str, value: Sized | None) -> Iterator[str]:
    """Names what is empty."""
    if not value:
        yield f"{what}: it cannot be empty"


def check_color(what: str, color: object) -> Iterator[str]:
    """Names what is no color, but does not show it.

    Somebody may have entered it.
    """
    if color is None:
        return
    if isinstance(color, str):
        yield (
            f"{what} color: this text of {len(color)} characters is no "
            "color. Write a number such as 0x57F287, or layouts.Color.GREEN. "
            "Of a text such as '#57F287', int(text.lstrip('#'), 16) makes one"
        )
    elif isinstance(color, bool) or not isinstance(color, int):
        yield f"{what} color: {places.explain_kind(color, 'a number')}"
    elif not 0 <= color <= _WHITE:
        yield (
            f"{what} color: this number is no color. They go from 0x000000 "
            "to 0xFFFFFF, without an alpha part as in 0xFF57F287"
        )
