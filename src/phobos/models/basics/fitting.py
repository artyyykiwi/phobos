"""Whether a field is what somebody looks for, or ever can be."""

from __future__ import annotations

from collections.abc import Mapping
import datetime
import inspect
import re
import types
import typing
from typing import Final, TypeGuard

import msgspec

from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.expressions import emojis
from phobos.models.guilds import members
from phobos.models.users import users

_UPLOADED_EMOJI: Final = re.compile(r"<a?:\w+:([0-9]+)>")
"""How Discord writes an emoji of a server into a message."""

_THINGS: Final = (unique.Identified, members.Member, emojis.PartialEmoji)
"""What has an ID, or can have one."""

_PEOPLE: Final = (users.User, members.Member)
_LISTS: Final = (tuple, list, Mapping)
_NO_TEXT: Final = (*_THINGS, *_LISTS, int, float, datetime.datetime)
"""What is never equal to a text."""


def fits(value: object, wanted: object) -> bool:
    """Whether both are the same, or one stands for the other.

    Args:
        value: What is in the field.
        wanted: What somebody looks for. It can also be the ID of the
            thing, the text of an emoji, or a list.
    """
    if value == wanted:
        return True
    if isinstance(value, emojis.PartialEmoji) and isinstance(wanted, str):
        uploaded = _UPLOADED_EMOJI.fullmatch(wanted)
        return uploaded is not None and value.id == int(uploaded[1])
    if _is_tuple(value) and _is_list(wanted):
        return value == tuple(wanted)
    if isinstance(value, int) or isinstance(wanted, int):
        number = _find_number(value)
        return number is not None and number == _find_number(wanted)
    return False


def find_misfit(
    kind: type,
    name: str,
    wanted: object,
    *,
    instead: str,
    example: object = None,
) -> str:
    """Says why a field can never be what somebody looks for.

    `models.find` and `wait_for` ask this, because such a mistake would
    only look like bad luck.

    Args:
        kind: The class with the field.
        name: The name of the field.
        wanted: What somebody looks for.
        instead: What to write for everything that is more than one
            value, such as `a loop`.
        example: A value of the field. It helps where the class does not
            say what the field can be.

    Returns:
        What is wrong, and what to write. Nothing if it could fit, or if
        nobody can know that. The value is not in the text, because it
        may be private.
    """
    kinds = _list_kinds(kind, name)
    if not kinds and isinstance(example, (snowflakes.Snowflake, *_THINGS)):
        kinds = (type(example),)
    if not kinds or any(_can_fit(each, wanted) for each in kinds):
        return ""
    if inspect.isroutine(wanted):
        return (
            f"{name} needs a value, but this is a function. Write {instead} "
            "instead."
        )
    has, given = _describe(kinds[0]), _describe(type(wanted))
    if issubclass(kinds[0], emojis.PartialEmoji) and isinstance(wanted, str):
        return (
            f"{name} is {has}, but this text is none. Write the emoji "
            "itself, such as 👍, or <:name:id> for one that somebody "
            "uploaded."
        )
    if issubclass(kinds[0], _LISTS):
        advice = f"To look into the list, write {instead} with `in`."
    elif issubclass(kinds[0], (snowflakes.Snowflake, *_THINGS)):
        advice = "Give the object, or its ID as a number, such as int(...)."
    elif issubclass(kinds[0], str):
        advice = "Write it as a text."
    else:
        advice = f"Give {has}."
    return f"{name} is {has}, but this is {given}. {advice}"


def _can_fit(kind: type, wanted: object) -> bool:
    """Whether a value of this class can be the same as this one."""
    if inspect.isroutine(wanted):
        return False
    if isinstance(wanted, str) and issubclass(kind, emojis.PartialEmoji):
        is_uploaded = _UPLOADED_EMOJI.fullmatch(wanted) is not None
        return is_uploaded or not wanted.isascii()
    if isinstance(wanted, _THINGS) and issubclass(kind, _THINGS):
        # A member and a user are the same person.
        both = _PEOPLE if isinstance(wanted, _PEOPLE) else type(wanted)
        return isinstance(wanted, kind) or issubclass(kind, both)
    never: tuple[type, ...] = ()
    if isinstance(wanted, str):
        never = _NO_TEXT
    elif isinstance(wanted, (int, *_THINGS)):
        never = (str, *_LISTS)
    return not issubclass(kind, never)


def _list_kinds(kind: type, name: str) -> tuple[type, ...]:
    """Returns what a field can be, or nothing if nobody can know it."""
    if not issubclass(kind, msgspec.Struct):
        return ()
    try:
        fields = msgspec.structs.fields(kind)
    except (NameError, TypeError):  # A name in it may not exist.
        return ()
    for field in fields:
        if field.name == name:
            return _split(field.type)
    return ()


def _split(annotation: object) -> tuple[type, ...]:
    """Returns the classes in an annotation such as `User | None`."""
    parts: tuple[object, ...] = (annotation,)
    # `X | Y` and `Optional[X]` are not the same before Python 3.14.
    if typing.get_origin(annotation) in (types.UnionType, typing.Union):
        parts = typing.get_args(annotation)
    found = [typing.get_origin(part) or part for part in parts]
    kinds = [each for each in found if isinstance(each, type)]
    if len(kinds) < len(found):
        return ()  # Somebody wrote more than classes.
    return tuple(each for each in kinds if each is not types.NoneType)


def _find_number(value: object) -> int | None:
    """Returns an ID, or the ID of an object."""
    if isinstance(value, int):
        return value
    if isinstance(value, unique.Identified | emojis.PartialEmoji):
        return value.id
    if isinstance(value, members.Member) and value.user is not None:
        return value.user.id
    return None


def _describe(kind: type) -> str:
    """Says what something is, for people."""
    for kinds, text in (
        (_PEOPLE, "a person"),
        (emojis.PartialEmoji, "an emoji"),
        (snowflakes.Snowflake, "an ID"),
        (str, "a text"),
        (_LISTS, "a list"),
    ):
        if issubclass(kind, kinds):
            return text
    return "a number" if kind in (int, float) else f"a {kind.__name__}"


def _is_list(value: object) -> TypeGuard[list[object]]:
    """Whether it is one, in a form that all type checkers accept."""
    return isinstance(value, list)


def _is_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    """Whether it is one, in a form that all type checkers accept."""
    return isinstance(value, tuple)
