"""The functions that ask for something that people write.

Each one exists twice for the type checker, because `default=None` also
changes the type of the value.
"""

from collections.abc import Mapping, Sequence
import datetime
from typing import Any, overload

import msgspec

from phobos import models
from phobos.options import base
from phobos.options import durations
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
    min_length: int | None = None,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[str]: ...
@overload
def string(
    description: str = "",
    *,
    default: None,
    min_length: int | None = None,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[str | None]: ...
def string(
    description: str = "",
    *,
    default: str | msgspec.UnsetType | None = msgspec.UNSET,
    min_length: int | None = None,
    max_length: int | None = None,
    choices: Choices[str] = (),
    autocomplete: bool = False,
) -> base.Option[Any]:
    """Asks for text.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out.
        min_length: The fewest characters, up to 6000.
        max_length: The most characters, up to 6000.
        choices: The only values that people can pick, up to 25.
        autocomplete: Whether the command suggests values.
    """
    return kinds.StringOption(
        description=description,
        default=default,
        min_length=min_length,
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
def duration(
    description: str = "",
    *,
    default: datetime.timedelta = ...,
    min_value: datetime.timedelta | None = None,
    max_value: datetime.timedelta | None = None,
) -> base.Option[datetime.timedelta]: ...
@overload
def duration(
    description: str = "",
    *,
    default: None,
    min_value: datetime.timedelta | None = None,
    max_value: datetime.timedelta | None = None,
) -> base.Option[datetime.timedelta | None]: ...
def duration(
    description: str = "",
    *,
    default: datetime.timedelta | msgspec.UnsetType | None = msgspec.UNSET,
    min_value: datetime.timedelta | None = None,
    max_value: datetime.timedelta | None = None,
) -> base.Option[Any]:
    """Asks for a span of time, such as `10m`, `2h30m` or `1d`.

    People write numbers with `w`, `d`, `h`, `m` or `s` for weeks, days,
    hours, minutes and seconds. Discord has no such option, so for
    Discord it is text. Say in the description how to write it.

    Args:
        description: What people read beside the option.
        default: What the command gets without an answer. An option with
            a default may be left out. Only a default can be nothing,
            which is `datetime.timedelta()`.
        min_value: The shortest time that people can enter.
        max_value: The longest time that people can enter. Without it,
            that is 1000 years.
    """
    return durations.DurationOption(
        description=description,
        default=default,
        min_value=min_value,
        max_value=max_value,
    )
