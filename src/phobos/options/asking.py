"""The functions that people call to ask for something.

Each one exists twice for the type checker, because `default=None` also
changes the type of the value.
"""

from collections.abc import Mapping, Sequence
from typing import Any, overload

import msgspec

from phobos import models
from phobos.options import base
from phobos.options import ids
from phobos.options import kinds

type Choices[T] = Sequence[T] | Mapping[str, T]
"""Values to pick from. A mapping gives each one a name to show."""


def choices_from[T: str | int | float](
    values: Choices[T],
) -> tuple[models.CommandChoice[T], ...]:
    """Turns `["small", "large"]` or `{"Small": 1}` into choices."""
    pairs = (
        values.items()
        if isinstance(values, Mapping)
        else [(str(value), value) for value in values]
    )
    return tuple(
        models.CommandChoice(name=name, value=value) for name, value in pairs
    )


@overload
def string(
    description: str = "",
    *,
    default: str = ...,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[str]: ...
@overload
def string(
    description: str = "",
    *,
    default: None,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[str | None]: ...
def string(
    description: str = "",
    *,
    default: str | msgspec.UnsetType | None = msgspec.UNSET,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[Any]:
    """Asks for text.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out.
        max_length: The most characters, up to 6000.
        choices: The only values that people can pick, up to 25.
        autocomplete: Whether the command suggests values.
    """
    return kinds.StringOption(
        description=description,
        default=default,
        max_length=max_length,
        choices=choices_from(choices),
        autocomplete=autocomplete,
    )


@overload
def integer(
    description: str = "",
    *,
    default: int = ...,
    min_value: int | None = None,
    max_value: int | None = None,
    choices: Choices[int] = (),
    autocomplete: bool = False,
) -> base.Option[int]: ...
@overload
def integer(
    description: str = "",
    *,
    default: None,
    min_value: int | None = None,
    max_value: int | None = None,
    choices: Choices[int] = (),
    autocomplete: bool = False,
) -> base.Option[int | None]: ...
def integer(
    description: str = "",
    *,
    default: int | msgspec.UnsetType | None = msgspec.UNSET,
    min_value: int | None = None,
    max_value: int | None = None,
    choices: Choices[int] = (),
    autocomplete: bool = False,
) -> base.Option[Any]:
    """Asks for a whole number.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out.
        min_value: The smallest number that people can enter.
        max_value: The largest number that people can enter.
        choices: The only values that people can pick, up to 25.
        autocomplete: Whether the command suggests values.
    """
    return kinds.IntegerOption(
        description=description,
        default=default,
        min_value=min_value,
        max_value=max_value,
        choices=choices_from(choices),
        autocomplete=autocomplete,
    )


@overload
def number(
    description: str = "",
    *,
    default: float = ...,
    min_value: float | None = None,
    max_value: float | None = None,
    choices: Choices[float] = (),
    autocomplete: bool = False,
) -> base.Option[float]: ...
@overload
def number(
    description: str = "",
    *,
    default: None,
    min_value: float | None = None,
    max_value: float | None = None,
    choices: Choices[float] = (),
    autocomplete: bool = False,
) -> base.Option[float | None]: ...
def number(
    description: str = "",
    *,
    default: float | msgspec.UnsetType | None = msgspec.UNSET,
    min_value: float | None = None,
    max_value: float | None = None,
    choices: Choices[float] = (),
    autocomplete: bool = False,
) -> base.Option[Any]:
    """Asks for a number that may have decimals.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out.
        min_value: The smallest number that people can enter.
        max_value: The largest number that people can enter.
        choices: The only values that people can pick, up to 25.
        autocomplete: Whether the command suggests values.
    """
    return kinds.NumberOption(
        description=description,
        default=default,
        min_value=min_value,
        max_value=max_value,
        choices=choices_from(choices),
        autocomplete=autocomplete,
    )


@overload
def boolean(
    description: str = "", *, default: bool = ...
) -> base.Option[bool]: ...
@overload
def boolean(
    description: str = "", *, default: None
) -> base.Option[bool | None]: ...
def boolean(
    description: str = "",
    *,
    default: bool | msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for yes or no.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out.
    """
    return kinds.BooleanOption(description=description, default=default)


@overload
def user(description: str = "") -> base.Option[ids.UserId]: ...
@overload
def user(
    description: str = "", *, default: None
) -> base.Option[ids.UserId | None]: ...
def user(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a person. The command gets the ID.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return kinds.UserOption(description=description, default=default)


@overload
def member(description: str = "") -> base.Option[models.Member]: ...
@overload
def member(
    description: str = "", *, default: None
) -> base.Option[models.Member | None]: ...
def member(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a person who is in this server.

    The command gets the whole member, so it can use `member.ban()`. In
    chat, people must mention somebody for that.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return kinds.MemberOption(description=description, default=default)


@overload
def channel(description: str = "") -> base.Option[ids.ChannelId]: ...
@overload
def channel(
    description: str = "", *, default: None
) -> base.Option[ids.ChannelId | None]: ...
def channel(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a channel. The command gets the ID.

    In chat, it must be a channel of the same server that the person can
    see. What else they may do there, the command has to ask, because
    `hooks.Needs` looks only at the channel where they use the command.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return kinds.ChannelOption(description=description, default=default)


@overload
def role(description: str = "") -> base.Option[ids.RoleId]: ...
@overload
def role(
    description: str = "", *, default: None
) -> base.Option[ids.RoleId | None]: ...
def role(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a role. The command gets the ID.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return kinds.RoleOption(description=description, default=default)


@overload
def attachment(description: str = "") -> base.Option[models.Attachment]: ...
@overload
def attachment(
    description: str = "", *, default: None
) -> base.Option[models.Attachment | None]: ...
def attachment(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a file.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return kinds.AttachmentOption(description=description, default=default)
