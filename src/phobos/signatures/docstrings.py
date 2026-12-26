"""Reads the texts of a command from a Google docstring."""

import inspect
import re
from typing import Final

import msgspec

_SECTIONS: Final = ("Args:", "Arguments:")

# `sides: How many sides`, also as `sides (int): ...` or `*names: ...`.
_ENTRY: Final = re.compile(r"\*{0,2}(\w+)(?: \(.*?\))?:\s*(.*)")


class Docstring(msgspec.Struct, frozen=True, kw_only=True):
    """The parts of a docstring that people see in Discord."""

    summary: str
    """The first line."""

    arguments: dict[str, str]
    """The text under `Args:` for each name."""


def read(text: str | None) -> Docstring:
    """Takes a docstring apart.

    A final full stop is dropped, because texts in Discord have none.

    Raises:
        ValueError: A text under `Args:` belongs to no name.
    """
    lines = inspect.cleandoc(text or "").splitlines()
    start = next(
        (after for after, line in enumerate(lines, 1) if line in _SECTIONS),
        len(lines),
    )
    return Docstring(
        summary=_without_stop(lines[0]) if lines else "",
        arguments=_read_arguments(lines[start:]),
    )


def _read_arguments(lines: list[str]) -> dict[str, str]:
    """Reads the entries under `Args:` until the next section."""
    found: dict[str, list[str]] = {}
    name = ""
    margin = 0
    for line in filter(str.strip, lines):
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            break  # The next section begins.
        margin = margin or indent
        text = line.strip()
        if indent > margin:
            found[name].append(text)
            continue
        entry = _ENTRY.fullmatch(text)
        if entry is None:
            raise ValueError(
                f"{text!r} in the docstring has no name. "
                "Write it as `name: text`, or indent it more."
            )
        name = entry[1]
        found[name] = [entry[2]]
    return {
        name: _without_stop(" ".join(filter(None, parts)))
        for name, parts in found.items()
    }


def _without_stop(text: str) -> str:
    """Drops one full stop at the end, but keeps `...`."""
    return text if text.endswith("..") else text.removesuffix(".")
