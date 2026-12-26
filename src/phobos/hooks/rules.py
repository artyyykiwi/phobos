"""Finds checks, hooks and methods that could not work."""

from collections.abc import Callable, Sequence
import difflib
import inspect
from typing import Final

from phobos import callables
from phobos import errors
from phobos.hooks import around
from phobos.hooks import checks as checks_lib

_GUARDS: Final = ("checks", "hooks", "ephemeral")
"""Without these, a command could do or show too much."""

_ALIKE: Final = 0.85
"""`check` is so close to `checks`, but `books` is not to `hooks`."""


def check_spelling(
    owner: str, usable: object, *, guards: Sequence[str] = _GUARDS
) -> None:
    """Refuses `check = [...]`, because its checks would never run.

    Python takes any name in a class, so nobody else notices.

    Args:
        owner: The name of the class.
        usable: The object with the attributes.
        guards: The names that somebody could have meant.

    Raises:
        errors.CommandError: An attribute looks like a typing mistake.
    """
    methods = [
        name
        for name in guards
        if inspect.isroutine(getattr(usable, name, None))
    ]
    others = [name for name in guards if name not in methods]
    for place in (usable, *type(usable).__mro__):
        for name, value in vars(place).items():
            if name in guards or name.startswith("_"):
                continue
            # A method named `check` is no mistake, and neither is an
            # option or a list named `save`.
            meant: Sequence[str] = ()
            if inspect.isroutine(value):
                meant = methods
            elif isinstance(value, list | tuple | bool):
                meant = others
            if close := difflib.get_close_matches(
                name, meant, n=1, cutoff=_ALIKE
            ):
                raise errors.CommandError(
                    f"{owner}: Phobos does not know {name!r}. Did you mean "
                    f"{close[0]}? If not, choose another name."
                )


def check_methods(
    owner: str,
    usable: object,
    names: Sequence[str],
    *,
    error: type[errors.PhobosError] = errors.CommandError,
    called_by: str | None = None,
) -> None:
    """Refuses methods without `async`, or with other parameters.

    Args:
        owner: The name of the class.
        usable: The object with the methods.
        names: Which methods Phobos waits for.
        error: What to raise if one of them could not work.
        called_by: The method that calls them. If somebody replaced it,
            only they know what it passes in.
    """
    is_ours = called_by is None or callables.is_from_phobos(
        getattr(usable, called_by)
    )
    for name in names:
        if not inspect.iscoroutinefunction(getattr(usable, name)):
            raise error(
                f"{owner}.{name}: write it with async def, so it can wait."
            )
        problem = callables.find_method_problem(usable, name)
        if problem and is_ours:
            raise error(
                f"{owner}.{name}: {problem} What else it needs belongs into "
                "the class, such as options, or into __init__."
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
    checks: Sequence[checks_lib.Check],
    hooks: Sequence[around.Hook],
    *,
    is_enabled: Callable[[int], bool] | None = None,
) -> None:
    """Refuses checks and hooks that could not work.

    Python itself would notice only when somebody uses the command.

    Args:
        owner: Who gets the blame, such as the name of the class.
        checks: What runs before the work.
        hooks: What runs around it.
        is_enabled: What says if it works in a server.

    Raises:
        errors.CommandError: One of them is written the wrong way, or
            stands in the wrong list.
    """
    check_list(owner, "checks", checks)
    check_list(owner, "hooks", hooks)
    for check in checks:
        if not callables.is_async(check):
            raise errors.CommandError(
                f"{owner}: {_describe(check)} cannot be a check. A check is "
                "an async def that takes the context, or an object such as "
                "Cooldown(2, seconds=60). A hook belongs into hooks."
            )
        if problem := callables.find_problem(check, "context"):
            raise errors.CommandError(
                f"{owner}: {_describe(check)} cannot be a check, because "
                f"{problem}"
            )
    for hook in hooks:
        if isinstance(hook, type) or not callables.can_open(hook):
            raise errors.CommandError(
                f"{owner}: {_describe(hook)} cannot be a hook. A hook has "
                "@hooks.hook above it, or it is an object such as Limit(1). "
                "A check belongs into checks."
            )
        if problem := callables.find_problem(hook, "context"):
            raise errors.CommandError(
                f"{owner}: {_describe(hook)} cannot be a hook, because "
                f"{problem}"
            )
    if is_enabled is not None and (
        problem := callables.find_plain_problem(is_enabled, "guild_id")
    ):
        raise errors.CommandError(f"{owner}.is_enabled: {problem}")


def _describe(value: object) -> str:
    """Returns the name of a function, or of the class of an object."""
    return str(getattr(value, "__name__", type(value).__name__))
