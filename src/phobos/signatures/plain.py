"""The option for each type, and how people write both of them."""

from collections.abc import Mapping
import datetime
import enum
import json
import typing
from typing import Any, Final, Literal, TypeGuard

import msgspec

from phobos import callables
from phobos import models
from phobos import options as options_lib
from phobos.signatures import hints

OPTIONS: Final[Mapping[object, options_lib.Option[Any]]] = {
    str: options_lib.string(),
    int: options_lib.integer(),
    float: options_lib.number(),
    bool: options_lib.boolean(),
    datetime.timedelta: options_lib.duration(),
    options_lib.UserId: options_lib.user(),
    models.User: options_lib.whole_user(),
    models.Member: options_lib.member(),
    options_lib.ChannelId: options_lib.channel(),
    models.Channel: options_lib.whole_channel(),
    options_lib.RoleId: options_lib.role(),
    models.Role: options_lib.whole_role(),
    models.Attachment: options_lib.attachment(),
}
"""The option for each type that a parameter can have."""

_MODULES: Final = {
    "datetime": "datetime.",
    "phobos.models": "models.",
    "phobos.options": "commands.",
}
"""What stands before the types that are not built in."""


def find(base: object) -> options_lib.Option[Any] | None:
    """Returns the option that a type alone stands for, if there is one.

    Args:
        base: The type, such as `int` or `Literal["small", "large"]`.

    Raises:
        ValueError: Discord would refuse these choices.
    """
    if typing.get_origin(base) is Literal:
        values = typing.get_args(base)
        kinds: set[type] = {type(value) for value in values}
        if kinds not in ({str}, {int}):
            return None
        return msgspec.structs.replace(
            OPTIONS[kinds.pop()], choices=options_lib.choices_from(values)
        )
    return OPTIONS.get(base) if hints.is_class(base) else None


def find_type(option: options_lib.Option[Any]) -> object:
    """Returns the type that alone stands for such an option."""
    maker = name_maker(option)
    kinds = [
        kind for kind, each in OPTIONS.items() if name_maker(each) == maker
    ]
    return next(iter(kinds), object)


def name_maker(option: options_lib.Option[Any]) -> str:
    """Returns the function that makes this kind of option.

    Discord knows no difference between a person and a member, but the
    function gets something else.
    """
    return f"commands.{option.maker or option.kind.name.lower()}"


def list_settings(option: options_lib.Option[Any]) -> dict[str, object]:
    """Returns what somebody has set, except the description."""
    fields = msgspec.structs.fields(option)
    values = {field.name: getattr(option, field.name) for field in fields}
    return {
        field.name: values[field.name]
        for field in fields
        if field.name != "description" and values[field.name] != field.default
    }


def write_option(
    option: options_lib.Option[Any], *more: str, text: str = ""
) -> str:
    """Writes an option the way people write it.

    Args:
        option: The option.
        *more: More settings, such as `default=None`.
        text: The description, if the option has none.
    """
    kind = type(option)
    is_own = not callables.is_from_phobos(kind)
    settings = [
        f"{name}={_write(value)}"
        for name, value in list_settings(option).items()
    ]
    inside = [_write(option.description or text or "..."), *settings, *more]
    name = kind.__name__ if is_own else name_maker(option)
    return f"{name}({', '.join(inside)})"


def write_type(base: object) -> str:
    """Writes a type with the module that people import for it."""
    if not hints.is_class(base) or typing.get_origin(base) is not None:
        return hints.describe(base)
    module = ".".join(base.__module__.split(".")[:2])
    return _MODULES.get(module, "") + base.__name__


def _write(value: object) -> str:
    """Writes a value the way people write it."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if _is_choice(value):
        return _write(value.value)
    if isinstance(value, enum.Enum):
        return f"models.{type(value).__name__}.{value.name}"
    if _is_tuple(value):
        return f"[{', '.join(map(_write, value))}]"
    return repr(value)


def _is_choice(value: object) -> TypeGuard[models.CommandChoice[Any]]:
    """Whether this is a choice, in a form that all checkers accept."""
    return isinstance(value, models.CommandChoice)


def _is_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    """Whether this is a tuple, in a form that all checkers accept."""
    return isinstance(value, tuple)
