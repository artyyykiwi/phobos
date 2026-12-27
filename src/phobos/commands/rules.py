"""Finds mistakes in commands before Discord or a person does."""

from collections.abc import Mapping
from typing import Final

from phobos import errors
from phobos import models
from phobos import options as options_lib

_LONGEST_DESCRIPTION: Final = 100
_LONGEST_CLICK_NAME: Final = 32
_LARGEST_COMMAND: Final = 8000
"""The most characters in all texts of one slash command."""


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
