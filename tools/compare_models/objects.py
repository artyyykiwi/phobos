"""Reads `discord_objects.toml`: which class stands for which object."""

import fnmatch
import pathlib

import msgspec


class Entry(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    """What the file says about one class."""

    docs: tuple[str, ...] = ()
    api: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    partial_of: tuple[str, ...] = ()
    """Objects of which the class only holds a part, on purpose."""

    differences: dict[str, str] = {}
    """The reason for each field or value where Phobos differs."""


class Objects(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    """The whole file."""

    classes: dict[str, Entry] = {}
    skipped: dict[str, str] = {}
    """The reason for each thing that has no class."""


def read(file: pathlib.Path) -> Objects:
    """Reads the file.

    Raises:
        ValueError: The file is not valid. The text says where.
    """
    try:
        return msgspec.toml.decode(file.read_bytes(), type=Objects)
    except (ValueError, msgspec.MsgspecError) as error:
        raise ValueError(
            f"{file}: {error}. A class whose name has a dot needs quotes: "
            '[classes."events.TypingStart"]'
        ) from None


def covers(pattern: str, address: str) -> bool:
    """Checks whether an entry of `skipped` means this address.

    A page without a heading covers its tables and its examples.
    """
    if "#" not in pattern:
        address = address.partition("#")[0]
        if pattern.startswith("docs:"):
            address = address.replace("examples:", "docs:", 1)
    return pattern == address or fnmatch.fnmatchcase(address, pattern)
