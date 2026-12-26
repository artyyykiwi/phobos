"""Finds the options of one command, and checks them together."""

from collections.abc import Mapping
import re
from typing import Any, Final

from phobos.options import base

_MOST_OPTIONS = 25

# Discord allows letters and digits of every alphabet. Hindi and Thai
# also need their vowel signs, which Python does not count as letters.
_NAME: Final = re.compile(r"[-\w\u02bc\u0900-\u097f\u0e00-\u0e7f]{1,32}")


def find_in_class[T](owner: type, kind: type[T]) -> dict[str, T]:
    """Returns what a class asks for, with the inherited things first.

    Args:
        owner: The class.
        kind: What to look for, such as `Option`.
    """
    found: dict[str, T] = {}
    for parent in reversed(owner.__mro__):
        for name, value in vars(parent).items():
            if isinstance(value, kind):
                found[name] = value
            else:
                found.pop(name, None)  # A subclass took it away.
    return found


def check_name(name: str) -> None:
    """Refuses a name that Discord would refuse.

    The same rule holds for slash commands and for their options.

    Raises:
        ValueError: The name breaks the rule.
    """
    if not _NAME.fullmatch(name) or name != name.lower():
        raise ValueError(
            f"{name!r} cannot be a name in Discord. "
            "Use 1 to 32 small letters, digits, - or _."
        )


def arrange(
    options: Mapping[str, base.Option[Any]],
) -> dict[str, base.Option[Any]]:
    """Checks the options of a command and puts required ones first.

    Discord wants them in this order, and chat commands use it too.

    Args:
        options: The option for each name.

    Raises:
        ValueError: A name is wrong, or there are too many options.
    """
    for name in options:
        check_name(name)
    if len(options) > _MOST_OPTIONS:
        raise ValueError(
            f"{len(options)} options are too many. "
            f"Discord allows {_MOST_OPTIONS}."
        )
    return dict(
        sorted(options.items(), key=lambda item: not item[1].is_required)
    )
