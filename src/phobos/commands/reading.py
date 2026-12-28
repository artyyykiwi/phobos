"""Reads what people entered for a slash command."""

from collections.abc import Mapping
import contextlib
from typing import Any, Final, TypeGuard

from phobos import callables
from phobos import errors
from phobos import models
from phobos import options as options_lib

type Options = Mapping[str, options_lib.Option[Any]]

OUTDATED: Final = "This command has changed. Try again in a few minutes."
"""What people read when Discord shows them an old command."""


class NotHereError(errors.BadValueError):
    """Discord has not sent what belongs to an ID.

    For a member, this is somebody who is not in the server. Discord
    allows that, so the command itself is up to date.
    """


class NotCheckedError(errors.BadValueError):
    """Somebody entered what only Phobos could refuse.

    Discord knows nothing about times, or about the rules of an option
    of your own. So here, too, the command itself is up to date.
    """


def read_all(options: Options, data: models.InteractionData) -> dict[str, Any]:
    """Returns the values for one use of a command.

    Args:
        options: What the command asks for.
        data: What Discord sent.

    Raises:
        errors.BadValueError: A value does not fit, or Discord has an
            old form of the command.
        NotHereError: Discord has not sent the object behind an ID, such
            as a person who is not in this server.
        NotCheckedError: Discord could not know that a value is wrong.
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
    try:
        return _open(option, given, resolved)
    except NotHereError:
        raise
    except errors.BadValueError as refusal:
        if given.type != option.kind or _is_checked_by_discord(option):
            raise
        raise NotCheckedError(str(refusal)) from None


def _open(
    option: options_lib.Option[Any],
    given: models.CommandInput,
    resolved: models.Resolved,
) -> object:
    """Gives an option its value, or the object behind the ID."""
    if _is_whole(option) or option.kind is models.OptionType.ATTACHMENT:
        # An option of your own can take a file without `WholeOption`.
        things = (
            option.list_found(resolved)
            if _is_whole(option)
            else resolved.attachments
        )
        thing = _find(things, given)
        if thing is None and given.type == option.kind:
            raise NotHereError(f"`{given.name}` must be {option.wanted}.")
        return option.read(given.name, thing)
    value = option.read(given.name, given.value)
    if _has_channel(option):
        option.check_channel(given.name, _find(resolved.channels, given))
    return value


def _find[T](
    things: Mapping[models.Snowflake, T], given: models.CommandInput
) -> T | None:
    """Returns what Discord sent beside an ID."""
    known = {str(key): thing for key, thing in things.items()}
    return known.get(str(given.value))


def _is_checked_by_discord(option: options_lib.Option[Any]) -> bool:
    """Whether Discord itself knows all that this option asks for."""
    return callables.is_from_phobos(type(option)) and not isinstance(
        option, options_lib.DurationOption
    )


def _is_whole(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.WholeOption[Any]]:
    return isinstance(option, options_lib.WholeOption)


def _has_channel(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChannelLimits[Any]]:
    return isinstance(option, options_lib.ChannelLimits)
