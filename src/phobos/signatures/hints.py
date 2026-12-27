"""Takes one annotation apart."""

import types
import typing
from typing import Annotated, Any, Final, TypeGuard

import msgspec

from phobos import options as options_lib
from phobos import shared as shared_lib

_ASKING: Final = (
    options_lib.string,
    options_lib.integer,
    options_lib.number,
    options_lib.boolean,
    options_lib.user,
    options_lib.member,
    options_lib.channel,
    options_lib.role,
    options_lib.attachment,
)
"""The functions that make an option. People may forget to call one."""

# `X | Y` and `Optional[X]` are two different things before Python 3.14.
_UNIONS: Final = (types.UnionType, typing.Union)


class Hint(msgspec.Struct, frozen=True, kw_only=True):
    """What an annotation says about a parameter."""

    base: object
    """The type itself, such as `int` or `Literal["small", "large"]`."""

    option: options_lib.Option[Any] | None = None
    """The option inside `Annotated`."""

    may_be_none: bool = False
    is_shared: bool = False


def take_apart(annotation: object) -> Hint:
    """Reads an annotation whose names are already known.

    A union of several types stays in one piece, because no option can
    hold it.

    Raises:
        ValueError: The option in it is written the wrong way.
    """
    origin = typing.get_origin(annotation)
    inside = typing.get_args(annotation)
    if shared_lib.Shared in (annotation, origin):
        # People may forget the brackets. Then there is nothing inside.
        return Hint(base=next(iter(inside), None), is_shared=True)
    if isinstance(annotation, typing.TypeAliasType):
        return take_apart(annotation.__value__)
    if isinstance(annotation, typing.TypeVar):
        return take_apart(annotation.__bound__ or Any)
    if origin is Annotated:
        return _add_option(take_apart(inside[0]), inside[1:])
    if origin in _UNIONS:
        others = [each for each in inside if each is not types.NoneType]
        if len(others) == 1:
            hint = take_apart(others[0])
            return msgspec.structs.replace(hint, may_be_none=True)
    return Hint(base=annotation)


def list_classes(base: object) -> tuple[type, ...]:
    """Returns the classes in a type or a union, such as `int | str`.

    `Any` becomes `object`, because both hold everything.

    Raises:
        ValueError: Something in it is no class.
    """
    if base is Any:
        return (object,)
    origin = typing.get_origin(base)
    if origin in _UNIONS:
        return tuple(
            kind
            for each in typing.get_args(base)
            for kind in list_classes(take_apart(each).base)
        )
    kind = origin or base
    if not isinstance(kind, type):
        raise ValueError(f"{describe(base)} is no class")
    return (kind,)


def is_class(value: object) -> TypeGuard[type]:
    """Whether this is one class. `list[int]` counts as one too."""
    origin = typing.get_origin(value)
    # For Python, `Any` is a class as well.
    return (
        isinstance(origin or value, type)
        and origin not in _UNIONS
        and value is not Any
    )


def describe(value: object) -> str:
    """Writes a type the way people write it."""
    if isinstance(value, type) and typing.get_origin(value) is None:
        return value.__name__
    return str(value).replace("typing.", "")


def _add_option(hint: Hint, extras: tuple[object, ...]) -> Hint:
    """Finds the option in `Annotated`, and skips notes for others."""
    for extra in extras:
        for ask in _ASKING:
            if extra is ask:
                name = f"commands.{ask.__name__}"
                raise ValueError(f"{name} needs brackets: {name}(...)")
        if _is_option(extra):
            if hint.option is not None:
                raise ValueError("It has two options. Remove one of them")
            hint = msgspec.structs.replace(hint, option=extra)
    return hint


def _is_option(value: object) -> TypeGuard[options_lib.Option[Any]]:
    """Whether this is an option, in a form that all checkers accept."""
    return isinstance(value, options_lib.Option)
