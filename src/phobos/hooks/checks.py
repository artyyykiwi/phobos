"""Says no to people who may not use a command."""

from collections.abc import Callable, Coroutine, Sequence
from typing import Any

from phobos import errors
from phobos import interactions
from phobos import permissions

type Check = Callable[[interactions.Context], Coroutine[Any, Any, object]]
"""Raises `errors.CheckFailedError` to refuse someone, with a reason.

Returning `False`, or anything else that counts as false, refuses too.
Only `None` lets people through, because a function without `return`
gives that. A call without `await` is no answer, so it refuses too, and
the log has an error.
"""


async def guild_only(context: interactions.Context) -> None:
    """Refuses commands used in direct messages."""
    if context.guild_id is None:
        raise errors.CheckFailedError("This only works in a server.")


class HasRole:
    """Refuses everybody who has none of these roles.

    Example:
        @app.command(checks=[hooks.HasRole(PILOT_ID, CAPTAIN_ID)])

    A role is in one server only, so in all other servers this refuses
    everybody, also administrators.
    """

    def __init__(self, *role_ids: int) -> None:
        """Remembers the roles.

        Args:
            *role_ids: The IDs of the roles. One of them is enough.

        Raises:
            ValueError: There is no ID, or something else than an ID.
        """
        _check_ids("HasRole", role_ids)
        self._role_ids = role_ids

    async def __call__(self, context: interactions.Context) -> None:
        """Looks at the roles of the person."""
        await guild_only(context)
        mine = () if context.member is None else context.member.roles
        if not set(self._role_ids).intersection(mine):
            # Discord shows the name of each role, and pings nobody.
            names = ", ".join(f"<@&{role:d}>" for role in self._role_ids)
            which = "the role" if len(self._role_ids) == 1 else "one of these"
            raise errors.CheckFailedError(f"You need {which}: {names}.")


class OnlyFor:
    """Refuses everybody except these people, for example for you.

    Example:
        @app.command(checks=[hooks.OnlyFor(MY_USER_ID)])
    """

    def __init__(self, *user_ids: int) -> None:
        """Remembers the people.

        Args:
            *user_ids: The IDs of the people.

        Raises:
            ValueError: There is no ID, or something else than an ID.
        """
        _check_ids("OnlyFor", user_ids)
        self._user_ids = user_ids

    async def __call__(self, context: interactions.Context) -> None:
        """Compares the ID of the person."""
        if context.user.id not in self._user_ids:
            raise errors.CheckFailedError("This is not for you.")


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
            ValueError: There is no permission in it, or it is a list.
        """
        _check_needed("Needs", needed)
        self.needed = needed

    async def __call__(self, context: interactions.Context) -> None:
        """Looks at what the person may do in this channel."""
        await guild_only(context)
        allowed = await context.fetch_permissions()
        if not allowed.allows(self.needed):
            missing = ", ".join((self.needed & ~allowed).titles())
            raise errors.CheckFailedError(
                f"You need these permissions: {missing}."
            )


class BotNeeds:
    """Refuses everybody while the bot itself lacks some permissions.

    So the person reads what is missing before anything has happened. It
    looks at the channel where somebody uses the command.

    Example:
        BAN = permissions.Permissions.BAN_MEMBERS

        @app.command(checks=[hooks.Needs(BAN), hooks.BotNeeds(BAN)])

    A permission is not always enough. Discord also wants the highest
    role of the bot to be above the member or the role in question.
    """

    def __init__(self, needed: permissions.Permissions) -> None:
        """Remembers what the bot needs.

        Args:
            needed: One permission, or several joined with `|`.

        Raises:
            ValueError: There is no permission in it.
        """
        _check_needed("BotNeeds", needed)
        self.needed = needed

    async def __call__(self, context: interactions.Context) -> None:
        """Looks at what the bot may do in this channel."""
        allowed = await context.fetch_own_permissions()
        if not allowed.allows(self.needed):
            # In a direct message, nobody could give it to the bot.
            await guild_only(context)
            missing = ", ".join((self.needed & ~allowed).titles())
            raise errors.CheckFailedError(
                f"I need these permissions: {missing}."
            )


def _check_needed(owner: str, needed: object) -> None:
    """Refuses what is no permission, before anybody uses it.

    Raises:
        ValueError: The text says what to write.
    """
    if not isinstance(needed, permissions.Permissions) or not needed:
        raise ValueError(
            f"{owner}(...) wants at least one permission, such as "
            "permissions.Permissions.BAN_MEMBERS. Join several with |."
        )


def _check_ids(owner: str, given: Sequence[object]) -> None:
    """Refuses what is no ID. It would never fit, and nobody knows why.

    Raises:
        ValueError: The text says what to write.
    """
    if not given or not all(isinstance(one, int) for one in given):
        raise ValueError(
            f"{owner}(...) wants one ID or more, as numbers and without a "
            f"list, such as {owner}(1100000000000000000)."
        )
