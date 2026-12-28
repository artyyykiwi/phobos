"""Finds mistakes in commands before Discord or a person does."""

from collections.abc import Mapping
import enum
import inspect
from typing import Final

from phobos import callables
from phobos import errors
from phobos import models
from phobos import options as options_lib
from phobos import signatures

_LONGEST_DESCRIPTION: Final = 100
_LONGEST_CLICK_NAME: Final = 32
_LARGEST_COMMAND: Final = 8000
"""The most characters in all texts of one slash command."""

IGNORED: Final[Mapping[str, str]] = {
    **dict.fromkeys(
        ("default_member_permissions", "default_permission"),
        "Use needs, such as needs = permissions.Permissions.BAN_MEMBERS. It "
        "hides the command, and it also checks the person.",
    ),
    **dict.fromkeys(
        ("contexts", "dm_permission"),
        "For a command that works only in servers, use guild_only = True.",
    ),
    "integration_types": "Only to_model of a class can set it.",
}
"""Discord's names for who can use a command, and what to do instead.

Phobos does not read them, so without an error a command would be open.
"""

_ONLY_FOR: Final = "Write checks = [hooks.OnlyFor(YOUR_ID)]."

ADVICE: Final[Mapping[str, str]] = {
    **IGNORED,
    "only_for": _ONLY_FOR,
    **dict.fromkeys(
        ("guild_ids", "guilds"),
        "Phobos uploads each command for all servers. For one server, use "
        "rest.bulk_overwrite_guild_application_commands(...).",
    ),
    "autocomplete": "Write a second function, and above it the name of the "
    'command with .suggests("name of the option").',
}
"""Words that people know from Discord or from other libraries."""

_PLACES: Final[Mapping[str, type[enum.IntEnum]]] = {
    "contexts": models.InteractionContextType,
    "integration_types": models.ApplicationIntegrationType,
}
"""The names in `IGNORED` that hold a list of places."""


def check_brackets(decorator: str, name: object) -> None:
    """Refuses `@app.command` where `@app.command()` belongs.

    Without the brackets, Python passes the function as the name.

    Args:
        decorator: What people wrote, such as `command`.
        name: What came in the place of the name.

    Raises:
        errors.CommandError: It is a function or a class.
    """
    if callable(name):
        example = "" if decorator == "command" else '"Its name"'
        raise errors.CommandError(
            f"{decorator} needs brackets. Write @...{decorator}({example}) "
            f"above {getattr(name, '__name__', 'the function')}."
        )


def check_texts(owner: str, name: str, description: str) -> None:
    """Checks what people read about a command or a group.

    Args:
        owner: Who gets the blame, such as the name of the class.
        name: What people write after the slash.
        description: What they read beside it.

    Raises:
        errors.CommandError: Discord would refuse one of them.
    """
    check_name(owner, name)
    if not description:
        raise errors.CommandError(
            f"{owner}: it has no description. Write one into the class, such "
            'as description = "Roll a die". A function has it in the '
            "decorator or the docstring."
        )
    if len(description) > _LONGEST_DESCRIPTION:
        raise errors.CommandError(
            f"{owner}: the description has {len(description)} characters, "
            f"but Discord allows {_LONGEST_DESCRIPTION}. Make it shorter."
        )


def check_name(owner: str, name: str) -> None:
    """Checks a name that people write, also an alias.

    Raises:
        errors.CommandError: Discord would refuse it.
    """
    try:
        options_lib.check_name(name)
    except ValueError as error:
        raise errors.CommandError(f"{owner}: {error}") from None


def check_click_name(owner: str, name: str) -> None:
    """Checks a name in the menu of a right click.

    Raises:
        errors.CommandError: Discord would refuse it.
    """
    if not name.strip() or len(name) > _LONGEST_CLICK_NAME:
        raise errors.CommandError(
            f"{owner}: {name!r} cannot be a name in a menu. Use 1 to "
            f"{_LONGEST_CLICK_NAME} characters. Spaces are fine."
        )


def check_switch(owner: str, name: str, value: object) -> None:
    """Refuses what is neither yes nor no.

    A check such as `hooks.guild_only` would count as yes, and `None`
    as no.

    Raises:
        errors.CommandError: It is no `bool`.
    """
    if not isinstance(value, bool):
        raise errors.CommandError(
            f"{owner}: {name} must be True or False, but it is {value!r}."
        )


def check_ignored(owner: str, command: object) -> None:
    """Refuses a limit that would change nothing.

    If somebody writes `default_member_permissions` into a class, and
    nobody reads it, everybody can use the command. The class can read
    it itself, or give it to Discord in its own `to_model`. And it can
    use such a name for something else, such as `contexts` for a `dict`
    of its own.

    Args:
        owner: Who gets the blame, such as the name of the class.
        command: The object with the attributes.

    Raises:
        errors.CommandError: An attribute has such a name.
    """
    only_for = inspect.getattr_static(command, "only_for", None)
    if _is_id(only_for) and not signatures.is_read(command, "only_for"):
        raise errors.CommandError(
            f"{owner}: Phobos does not read 'only_for' in a command, so "
            f"everybody could use it. {_ONLY_FOR}"
        )
    if not callables.is_from_phobos(getattr(command, "to_model", None)):
        return
    for name, advice in IGNORED.items():
        value = inspect.getattr_static(command, name, None)
        if _means_something(name, value) and not signatures.is_read(
            command, name
        ):
            raise errors.CommandError(
                f"{owner}: Phobos does not read {name!r}, so it would change "
                f"nothing. {advice} If you mean something else, choose "
                "another name."
            )


def _means_something(name: str, value: object) -> bool:
    """Whether a value is what Discord wants under one of its names.

    It counts as a number, as text and as a list of them.
    """
    parts = _list_parts(value)
    if name not in _PLACES:
        return all(isinstance(each, int | str) for each in parts)
    places = _PLACES[name]
    numbers = [int(place) for place in places]
    return bool(parts) and all(
        each.upper() in places.__members__
        if isinstance(each, str)
        else isinstance(each, int) and each in numbers
        for each in parts
    )


def _is_id(value: object) -> bool:
    """Whether this is the ID of somebody, or a list of IDs."""
    parts = _list_parts(value)
    return bool(parts) and all(
        each.isdecimal() if isinstance(each, str) else isinstance(each, int)
        for each in parts
    )


def _list_parts(value: object) -> list[object]:
    """Returns what is in a list or a set, or the one thing alone."""
    if isinstance(value, list | tuple | set | frozenset):
        return [*value]
    return [value]


def check_size(owner: str, model: models.ApplicationCommand | None) -> None:
    """Checks the size of a whole command, with all that is inside.

    Raises:
        errors.CommandError: Discord would refuse it.
    """
    size = 0 if model is None else _measure(model)
    if size > _LARGEST_COMMAND:
        raise errors.CommandError(
            f"{owner}: all names, descriptions and choices together have "
            f"{size} characters, but Discord allows {_LARGEST_COMMAND}. Make "
            "them shorter, or split the command."
        )


def _measure(
    model: models.ApplicationCommand | models.CommandOption,
) -> int:
    """Counts the characters that Discord counts."""
    choices = model.choices if isinstance(model, models.CommandOption) else ()
    return (
        _find_longest(model.name, model.name_localizations)
        + _find_longest(model.description, model.description_localizations)
        + sum(
            _find_longest(each.name, each.name_localizations)
            + len(str(each.value))
            for each in choices
        )
        + sum(_measure(option) for option in model.options)
    )


def _find_longest(
    text: str, others: Mapping[models.Locale, str] | None
) -> int:
    """Returns the size of a text in its longest language."""
    return max(len(each) for each in (text, *(others or {}).values()))
