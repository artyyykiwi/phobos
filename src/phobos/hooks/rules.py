"""Finds checks, hooks and methods that could not work."""

from collections.abc import Callable, Collection, Mapping, Sequence
import difflib
import functools
import inspect
import types
from typing import Final, TypeGuard

from phobos import callables
from phobos import errors
from phobos import permissions
from phobos import signatures
from phobos.hooks import around
from phobos.hooks import checks as checks_lib
from phobos.hooks import limits

_GUARDS: Final = ("checks", "hooks", "ephemeral", "needs")
"""Without these, a command could do or show too much."""

_ALIKE: Final = 0.85
"""`check` is so close to `checks`, but `books` is not to `hooks`."""

_READY: Final = (
    checks_lib.HasRole,
    checks_lib.OnlyFor,
    checks_lib.Needs,
    checks_lib.BotNeeds,
    limits.Cooldown,
)
"""The classes of the checks that come with Phobos."""

_NEEDS_ADVICE: Final = (
    "Use needs, such as needs = permissions.Permissions.BAN_MEMBERS."
)
ADVICE: Final[Mapping[str, str]] = {
    **dict.fromkeys(
        (
            "permissions",
            "permission",
            "required_permissions",
            "default_permissions",
            "user_permissions",
        ),
        _NEEDS_ADVICE,
    ),
    "bot_permissions": "Write checks = [hooks.BotNeeds(...)].",
    "owner_only": "Write checks = [hooks.OnlyFor(YOUR_ID)].",
    "cooldown": "Write checks = [hooks.Cooldown(1, seconds=30)].",
}
"""Words of other libraries, and what to do instead."""


def check_spelling(
    owner: str, usable: object, *, guards: Sequence[str] = _GUARDS
) -> None:
    """Refuses `check = [...]`, because its checks would never run.

    Python takes any name in a class, so nobody else notices. A name
    that the class reads itself is no mistake.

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
    lists = [
        name
        for name in guards
        if isinstance(getattr(usable, name, None), list | tuple | bool)
    ]
    others = [name for name in guards if name not in (*methods, *lists)]
    for place in (usable, *type(usable).__mro__):
        for name, value in vars(place).items():
            if name in guards or name.startswith("_"):
                continue
            if _is_used(usable, name, value):
                continue
            # A method named `check` is no mistake, and neither is an
            # option or a list named `save`.
            meant: Sequence[str] = ()
            if inspect.isroutine(value):
                meant = methods
                if _is_from_outside(value):
                    meant = [*methods, *lists]
            elif _has_permissions(value):
                meant = others
            elif isinstance(value, list | tuple | bool) or callables.is_async(
                value
            ):
                meant = lists
            close = difflib.get_close_matches(name, meant, 1, _ALIKE)
            if close and not signatures.is_read(usable, name):
                raise errors.CommandError(
                    f"{owner}: Phobos does not know {name!r}. Did you mean "
                    f"{close[0]}? If not, choose another name."
                )


def check_settings(
    owner: str,
    settings: Collection[str],
    *,
    known: Collection[str],
    advice: Mapping[str, str],
) -> None:
    """Refuses `check=[...]` in a decorator. It would let everybody in.

    Args:
        owner: Who gets the blame, such as the name of the function.
        settings: The words that somebody wrote.
        known: The words that there are.
        advice: What to do instead, for some of the others.

    Raises:
        errors.CommandError: There is no setting with such a name.
    """
    for name in settings:
        if name in known:
            continue
        if not (help_text := advice.get(name) or ADVICE.get(name)):
            *names, last = sorted(known)
            help_text = f"It can have {', '.join(names)} and {last}."
            if meant := errors.did_you_mean(name, [*names, last]):
                help_text = f"{meant.strip()} {help_text}"
        raise errors.CommandError(
            f"{owner}: there is no setting {name!r}. {help_text}"
        )


def check_unread(owner: str, usable: object) -> None:
    """Refuses a guard under a name that Phobos does not read.

    `cooldown = hooks.Cooldown(...)` in a class would do nothing, and
    nobody would hear of it. If the value stands in `checks` too, or if
    the class reads it itself, all is well. A name with an underscore
    belongs to the class too, and a `to_model` of its own can give a
    permission to Discord.

    Args:
        owner: The name of the class.
        usable: The object with the attributes.

    Raises:
        errors.CommandError: Somebody believes in a guard that is none.
    """
    places = type(usable).__mro__
    ours = next(each for each in places if callables.is_from_phobos(each))
    build = getattr(usable, "to_model", None)
    has_own_model = bool(build) and not callables.is_from_phobos(build)
    known = set[str](_GUARDS)
    for place in (usable, *places):
        for name, value in vars(place).items():
            # A switch such as `guild_only` has a check of its own.
            is_switch = isinstance(getattr(ours, name, None), bool)
            if name in known or name.startswith("_") or is_switch:
                continue
            known.add(name)  # What a parent has there is hidden now.
            advice = _find_advice(name, value)
            if not has_own_model and _is_lost_permission(name, value):
                advice = ADVICE.get(name, _NEEDS_ADVICE)
            is_used = _is_used(usable, name, value)
            if advice and not (is_used or signatures.is_read(usable, name)):
                raise errors.CommandError(
                    f"{owner}: Phobos does not read {name!r}, so it guards "
                    f"nothing. {advice} If your own code reads it, begin its "
                    "name with an underscore."
                )


def check_needs(owner: str, needs: object) -> None:
    """Refuses `needs` without a permission in it.

    Args:
        owner: Who gets the blame, such as the name of the class.
        needs: What somebody wrote there.

    Raises:
        errors.CommandError: This is no permission, or it is empty.
    """
    if not isinstance(needs, permissions.Permissions) or not needs:
        raise errors.CommandError(
            f"{owner}: needs must be a permission, such as "
            "needs=permissions.Permissions.BAN_MEMBERS. Join several with |."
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


def _find_advice(name: str, value: object) -> str:
    """Returns what to write, if this is a check in the wrong place."""
    if any(
        isinstance(each, _READY) or each is checks_lib.guild_only
        for each in (value if _is_list(value) else [value])
    ):
        return "Write checks = [...] with this check in it."
    is_for_owner = name == "owner_only" and value is True
    return ADVICE[name] if is_for_owner else ""


def _is_lost_permission(name: str, value: object) -> bool:
    """Whether somebody could mean this by `needs`.

    `MODERATOR = Permissions...` is only a name for a permission.
    """
    parts = value if _is_list(value) else [value]
    if not parts or name.isupper():
        return False
    word = name.lower()
    if "permission" in word or "perms" in word:
        return all(_read_permission(each) for each in parts)
    return _has_permissions(value) and ("require" in word or "needed" in word)


def _is_used(usable: object, name: str, value: object) -> bool:
    """Whether the checks of the same object have this value already.

    A permission counts if people must have it. `BotNeeds` asks only the
    bot, so it counts only for a name such as `bot_permissions`.
    """
    checks = getattr(usable, "checks", ())
    known = checks if _is_list(checks) else ()
    kinds = (checks_lib.Needs, checks_lib.BotNeeds)
    asking = kinds if "bot" in name else kinds[:1]
    asked = [each.needed for each in known if isinstance(each, asking)]
    needs = getattr(usable, "needs", None)
    if isinstance(needs, permissions.Permissions):
        asked.append(needs)

    def finds(part: object) -> bool:
        if any(part is each for each in known):
            return True
        needed = _read_permission(part)
        return bool(needed) and any(needed in each for each in asked)

    parts = value if _is_list(value) else [value]
    return bool(parts) and all(map(finds, parts))


def _read_permission(value: object) -> permissions.Permissions:
    """Returns a permission, also for its name. Nothing is no error."""
    if isinstance(value, permissions.Permissions):
        return value
    known = permissions.Permissions.__members__
    name = value.upper() if isinstance(value, str) else ""
    return known.get(name, permissions.Permissions(0))


def _is_from_outside(value: object) -> bool:
    """Whether a class got an `async def` that is no method of it.

    A method has the name of its class in front of its own. Since Python
    3.14, a partial in a class is a method too.
    """
    if not callables.is_async(value):
        return False
    if isinstance(value, types.FunctionType):
        return "." not in value.__qualname__
    return isinstance(value, functools.partial)


def _has_permissions(value: object) -> bool:
    """Whether this is a permission, or a list of them."""
    values = value if _is_list(value) and value else [value]
    return all(isinstance(each, permissions.Permissions) for each in values)


def _is_list(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, list | tuple)


def _describe(value: object) -> str:
    """Returns the name of a function, or of the class of an object."""
    return str(getattr(value, "__name__", type(value).__name__))
