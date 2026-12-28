"""Which event somebody means by a name such as `on_message`."""

import difflib
from typing import Final

from phobos import events

PREFIX: Final = "on_"
METHODS: Final = {
    PREFIX + name.lower(): kind
    for name, kind in (*events.KINDS.items(), *events.WEBHOOK_KINDS.items())
}
"""The event for each method name, such as `on_message_create`."""

_ALIKE: Final = 0.7  # How much of two names must match, from 0 to 1.

_ELSEWHERE: Final = {
    "on_guild_join": "on_guild_create",
    "on_guild_remove": "on_guild_delete",
    "on_member_ban": "on_guild_ban_add",
    "on_member_join": "on_guild_member_add",
    "on_member_unban": "on_guild_ban_remove",
    "on_message": "on_message_create",
    "on_message_edit": "on_message_update",
}
"""Names of other libraries that look like another event, or none."""


def guess_method(name: str) -> str:
    """Returns the method name that somebody most likely means.

    Args:
        name: What they wrote, with or without `on_`.

    Returns:
        One of `METHODS`, or nothing if none is close.
    """
    written = PREFIX + name.lower().removeprefix(PREFIX).removeprefix("raw_")
    if written in _ELSEWHERE:
        return _ELSEWHERE[written]
    close = difflib.get_close_matches(written, METHODS, n=1, cutoff=_ALIKE)
    return close[0] if close else ""


def guess_event(name: str) -> type[events.Event] | None:
    """Returns the event that somebody most likely means by a name.

    Other libraries have names such as `on_message`, and Discord has
    others. Only errors need this, to say what to write.

    Args:
        name: What they wrote, with or without `on_`.
    """
    return METHODS.get(guess_method(name))


def write_event(name: str) -> str:
    """Writes the event of a name as code, or an example of one."""
    kind = guess_event(name) or events.MessageCreate
    return f"events.{kind.__name__}"
