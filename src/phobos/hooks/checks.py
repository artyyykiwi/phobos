"""Says no to people who may not use a command."""

from collections.abc import Callable, Coroutine
from typing import Any

from phobos import errors
from phobos import interactions
from phobos import permissions

type Check = Callable[[interactions.Context], Coroutine[Any, Any, object]]
"""Raises `errors.CheckFailedError` to refuse someone."""


async def guild_only(context: interactions.Context) -> None:
    """Refuses commands used in direct messages."""
    if context.guild_id is None:
        raise errors.CheckFailedError("This only works in a server.")


class Needs:
    """Refuses people without some permissions.

    It looks at the channel where somebody uses the command. If the
    command does something in another one, ask for that one too, with
    `RESTClient.fetch_permissions`.

    Administrators may do everything. A direct message has no
    permissions, so there it refuses everybody.
    """

    def __init__(self, needed: permissions.Permissions) -> None:
        """Remembers what people need.

        Args:
            needed: One permission, or several joined with `|`.

        Raises:
            ValueError: There is no permission in it.
        """
        if not needed:
            raise ValueError(
                "Needs(...) wants at least one permission, such as "
                "permissions.Permissions.BAN_MEMBERS."
            )
        self._needed = needed

    async def __call__(self, context: interactions.Context) -> None:
        """Looks at what the person may do in this channel."""
        await guild_only(context)
        allowed = await context.fetch_permissions()
        if not allowed.allows(self._needed):
            missing = ", ".join((self._needed & ~allowed).titles())
            raise errors.CheckFailedError(
                f"You need these permissions: {missing}."
            )
