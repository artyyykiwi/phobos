"""Reads what people entered for a slash command."""

from collections.abc import Mapping
import contextlib
from typing import Any, Final

from phobos import errors
from phobos import models
from phobos import options as options_lib

type Options = Mapping[str, options_lib.Option[Any]]

OUTDATED: Final = "This command has changed. Try again in a few minutes."
"""What people read when Discord shows them an old command."""


def read_all(options: Options, data: models.InteractionData) -> dict[str, Any]:
    """Returns the values for one use of a command.

    Args:
        options: What the command asks for.
        data: What Discord sent.

    Raises:
        errors.BadValueError: A value does not fit, or Discord has an
            old form of the command.
    """
    values = {
        given.name: _read(options, given, data.resolved)
        for given in data.inputs
    }
    for name, option in options.items():
        if option.is_required and name not in values:
            raise errors.BadValueError(OUTDATED)
    return values


def read_some(
    options: Options, data: models.InteractionData
) -> dict[str, Any]:
    """Returns the values that are there while someone still types.

    Nobody has checked them yet, and Discord does not send files. So
    this leaves out what does not fit.

    Args:
        options: What the command asks for.
        data: What Discord sent.
    """
    values: dict[str, Any] = {}
    for given in data.inputs:
        with contextlib.suppress(errors.BadValueError):
            values[given.name] = _read(options, given, data.resolved)
    return values


def _read(
    options: Options, given: models.CommandInput, resolved: models.Resolved
) -> object:
    """Returns one value, in the type that the command wants."""
    if given.name not in options:
        raise errors.BadValueError(OUTDATED)
    option = options[given.name]
    value = given.value
    if option.kind is models.OptionType.ATTACHMENT:
        files = {str(key): file for key, file in resolved.attachments.items()}
        value = files.get(str(value))
    return option.read(given.name, value)
