"""Finds mistakes in commands before Discord or a person does."""

from collections.abc import Sequence
import inspect
from typing import Final

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import models
from phobos import options as options_lib

_LONGEST_DESCRIPTION: Final = 100
_LONGEST_CLICK_NAME: Final = 32
_LARGEST_COMMAND: Final = 8000
"""The most characters in all texts of one slash command."""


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


def check_methods(owner: str, command: object, names: Sequence[str]) -> None:
    """Refuses methods without `async`.

    Args:
        owner: The name of the class.
        command: The object with the methods.
        names: Which methods Phobos waits for.

    Raises:
        errors.CommandError: One of them is an ordinary method.
    """
    for name in names:
        if not inspect.iscoroutinefunction(getattr(command, name)):
            raise errors.CommandError(
                f"{owner}.{name}: write it with async def, so it can wait."
            )


def check_list(owner: str, name: str, value: object) -> None:
    """Refuses one thing in the place of a list.

    Args:
        owner: Who gets the blame, such as the name of the class.
        name: What the list is called.
        value: What somebody wrote there.

    Raises:
        errors.CommandError: This is no list. Text is none either.
    """
    if isinstance(value, str) or not isinstance(value, Sequence):
        raise errors.CommandError(
            f"{owner}: {name} must be a list. Put [ ] around it."
        )


def check_surroundings(
    owner: str,
    checks: Sequence[hooks_lib.Check],
    hooks: Sequence[hooks_lib.Hook],
) -> None:
    """Refuses checks and hooks that could not work.

    Python itself would notice only when somebody uses the command.

    Raises:
        errors.CommandError: One of them is written the wrong way, or
            stands in the wrong list.
    """
    check_list(owner, "checks", checks)
    check_list(owner, "hooks", hooks)
    for check in checks:
        if not _is_async(check):
            raise errors.CommandError(
                f"{owner}: {_describe(check)} cannot be a check. A check is "
                "an async def that takes the context, or an object such as "
                "Cooldown(2, seconds=60). A hook belongs into hooks."
            )
    for hook in hooks:
        if isinstance(hook, type) or _is_async(hook) or _is_bare(hook):
            raise errors.CommandError(
                f"{owner}: {_describe(hook)} cannot be a hook. A hook has "
                "@hooks.hook above it, or it is an object such as Limit(1). "
                "A check belongs into checks."
            )


def _measure(
    model: models.ApplicationCommand | models.CommandOption,
) -> int:
    """Counts the characters that Discord counts."""
    choices = model.choices if isinstance(model, models.CommandOption) else ()
    return (
        len(model.name)
        + len(model.description)
        + sum(len(each.name) + len(str(each.value)) for each in choices)
        + sum(_measure(option) for option in model.options)
    )


def _is_async(value: object) -> bool:
    """Whether this is an `async def`, or an object that acts so."""
    # A class is no check. People may forget the brackets after it.
    call = None if isinstance(value, type) else type(value).__call__
    return any(map(inspect.iscoroutinefunction, (value, call)))


def _is_bare(value: object) -> bool:
    """Whether somebody forgot `@hooks.hook` above the function."""
    return inspect.isasyncgenfunction(value)


def _describe(value: object) -> str:
    """Returns the name of a function, or of the class of an object."""
    return str(getattr(value, "__name__", type(value).__name__))
