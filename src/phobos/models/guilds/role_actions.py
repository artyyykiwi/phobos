"""What a bot can do with a role."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import servers
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos import permissions as permissions_lib
    from phobos.models.channels import channels as channels_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.sending import inputs


class RoleActions(connected.Connected):
    """The methods of a role."""

    __slots__ = ()

    id: snowflakes.Snowflake

    guild_id = servers.ServerID()
    """Its server. None if nobody can be sure of it."""

    async def edit(
        self,
        *,
        name: inputs.Maybe[str | None] = msgspec.UNSET,
        permissions: inputs.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        color: inputs.Maybe[int | None] = msgspec.UNSET,
        colors: inputs.Maybe[roles_lib.RoleColors | None] = msgspec.UNSET,
        hoist: inputs.Maybe[bool | None] = msgspec.UNSET,
        mentionable: inputs.Maybe[bool | None] = msgspec.UNSET,
        icon: inputs.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: inputs.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> roles_lib.Role:
        """Changes this role. What you leave out stays as it is.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.

        Args:
            name: Up to 100 characters.
            permissions: Everything that it allows from now on, also the
                old ones.
            color: The color of the names, such as `0xE74C3C`.
            colors: The same for two colors or three.
            hoist: Whether its people have a group of their own in the
                list.
            mentionable: Whether everyone can mention it.
            icon: The bytes of a picture next to the names. None removes
                it. Needs the feature `ROLE_ICONS`.
            unicode_emoji: A normal emoji instead of a picture. None
                removes it.
            reason: The text for the server's audit log.

        Raises:
            ValueError: `color` and `colors` are both there, or one of
                them is no color.
        """
        return await self._client.modify_guild_role(
            self._server,
            self.id,
            name=name,
            permissions=permissions,
            color=color,
            colors=colors,
            hoist=hoist,
            mentionable=mentionable,
            icon=icon,
            unicode_emoji=unicode_emoji,
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Deletes this role for good, and everyone loses it.

        The bot needs the permission MANAGE_ROLES.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_guild_role(
            self._server, self.id, reason=reason
        )

    async def fetch_permissions(self) -> permissions_lib.Permissions:
        """Returns what this role allows in its server.

        What everyone may do is in it too.
        """
        return await self._client.get_guild_role_permissions(
            self._server, self.id
        )

    async def fetch_channel_permissions(
        self,
        channel: channels_lib.Channel | int,
        *,
        implicit: inputs.Maybe[bool] = msgspec.UNSET,
    ) -> permissions_lib.Permissions:
        """Returns what this role may do in a channel.

        What everyone may do is in it too.
        `Member.fetch_channel_permissions` does the same for a person.
        For a call or a stage, the bot needs CONNECT too.

        The bot needs the permission VIEW_CHANNEL.

        Args:
            channel: The channel, or its ID.
            implicit: Whether to leave out what is useless, because the
                role cannot see or join the channel. It is True without
                this.
        """
        return await self._client.get_channel_role_permissions(
            unique.find_id(channel), self.id, implicit=implicit
        )
