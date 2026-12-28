"""The server that a role, a member or a message belongs to."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.guilds import guilds
    from phobos.models.sending import inputs


class ServerID:
    """The `guild_id` of a role or a member. Discord sends none.

    It works like a property. But an event may put a field with this
    name into its place, and type checkers allow that for no property.
    """

    def __get__(
        self, thing: object, kind: type | None = None
    ) -> snowflakes.Snowflake | None:
        """Returns the server, or None if nobody can be sure of it."""
        guild_id = connected.find_origin(thing).guild_id
        return None if guild_id is None else snowflakes.Snowflake(guild_id)


class GuildPartActions(connected.Connected):
    """The methods of what belongs to a server."""

    __slots__ = ()

    async def fetch_guild(
        self, *, with_counts: inputs.Maybe[bool] = msgspec.UNSET
    ) -> guilds.Guild:
        """Asks Discord for the server that this belongs to.

        This raises `errors.NotConnectedError` for a direct message, and
        for a message from a REST call, which does not know its server.

        Args:
            with_counts: Whether to tell about how many members there
                are and how many are online.
        """
        return await self._client.get_guild(
            self._server, with_counts=with_counts
        )
