"""Looks at the classes of Phobos."""

from collections.abc import Mapping, Sequence
import enum
import importlib
import re
import typing

import msgspec

from phobos import events
from phobos import models

type Members = type[enum.Enum]
type Fields = type[msgspec.Struct]


def find(name: str) -> type | None:
    """Finds a class by the name that the file of objects uses.

    Args:
        name: `User` means `models.User`. `events.TypingStart` and
            `permissions.Permissions` name their part of Phobos.
    """
    part, _, short = name.rpartition(".")
    try:
        module = importlib.import_module(f"phobos.{part or 'models'}")
    except ModuleNotFoundError:
        return None
    found = getattr(module, short, None)
    return found if isinstance(found, type) else None


def full_name(name: str) -> str:
    """Returns the name that a person writes in code."""
    return f"phobos.{name}" if "." in name else f"phobos.models.{name}"


def public() -> dict[str, type]:
    """Returns every public model and event that holds data."""
    return {
        start + name: kind
        for module, start in ((models, ""), (events, "events."))
        for name in module.__all__
        if isinstance(kind := getattr(module, name), type)
        and issubclass(kind, msgspec.Struct | enum.Enum)
    }


def is_table(value: object) -> typing.TypeGuard[Mapping[object, object]]:
    """Checks for a `dict`, whatever is in it."""
    return isinstance(value, Mapping)


def is_sequence(value: object) -> typing.TypeGuard[Sequence[object]]:
    """Checks for a list, whichever type the class prefers."""
    return isinstance(value, tuple | list)


def is_enum(kind: type) -> typing.TypeGuard[Members]:
    """Checks for a class with values."""
    return issubclass(kind, enum.Enum)


def is_struct(kind: type) -> typing.TypeGuard[Fields]:
    """Checks for a class with fields."""
    return issubclass(kind, msgspec.Struct)


def fields(kind: Fields) -> Mapping[str, msgspec.structs.FieldInfo]:
    """Returns the fields by their name in JSON."""
    return {field.encode_name: field for field in msgspec.structs.fields(kind)}


def renamed(kind: Fields) -> Mapping[str, str]:
    """Returns the attributes with another name than their JSON.

    The `_` in `from_` does not count. Python needs it.
    """
    return {
        field.name: field.encode_name
        for field in msgspec.structs.fields(kind)
        if field.name.strip("_") != field.encode_name.strip("_")
    }


def tag(kind: Fields) -> str | None:
    """Returns the field that msgspec itself reads and writes.

    `Button` has no attribute `type`, but its JSON always has one.
    """
    return kind.__struct_config__.tag_field


def spell(annotation: object) -> str:
    """Writes a type the way people do: `tuple[User, ...] | None`."""
    text = (
        annotation.__name__
        if isinstance(annotation, type) and not typing.get_args(annotation)
        else str(annotation)
    )
    return re.sub(r"\b(?:\w+\.)+(\w+)", r"\1", text)
