"""The calls about the roles of a server."""

from collections.abc import Sequence

import msgspec

from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import values


class RoleMethods(base.Caller):
    """The calls about the roles of a server."""

    async def get_guild_roles(self, guild_id: int) -> list[models.Role]:
        """Returns all roles of a server."""
        return await self._ask(
            list[models.Role],
            "GET",
            f"/guilds/{values.number(guild_id)}/roles",
        )

    async def get_guild_role(self, guild_id: int, role_id: int) -> models.Role:
        """Returns one role of a server."""
        return await self._ask(
            models.Role,
            "GET",
            f"/guilds/{values.number(guild_id)}"
            f"/roles/{values.number(role_id)}",
        )

    async def get_guild_role_member_counts(
        self, guild_id: int
    ) -> dict[models.Snowflake, int]:
        """Returns how many people have each role, by its ID.

        The role that everyone has is not in it.
        """
        return await self._ask(
            dict[models.Snowflake, int],
            "GET",
            f"/guilds/{values.number(guild_id)}/roles/member-counts",
        )

    async def get_guild_role_permissions(
        self, guild_id: int, role_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a role allows in a server.

        What everyone may do is in it too.
        """
        return (
            await self._ask(
                models.ComputedPermissions,
                "GET",
                f"/guilds/{values.number(guild_id)}"
                f"/permissions/role/{values.number(role_id)}",
            )
        ).permissions

    async def create_guild_role(
        self,
        guild_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        permissions: models.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        color: models.Maybe[int] = msgspec.UNSET,
        colors: models.Maybe[models.RoleColors] = msgspec.UNSET,
        hoist: models.Maybe[bool] = msgspec.UNSET,
        mentionable: models.Maybe[bool] = msgspec.UNSET,
        icon: models.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: models.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Role:
        """Makes a role in a server. It starts at the bottom.

        The bot can only allow what it may do itself.

        The bot needs the permission MANAGE_ROLES.

        Args:
            guild_id: The server.
            name: Up to 100 characters.
            permissions: What it allows. Without this, the same as
                everyone may do. `Permissions(0)` allows nothing.
            color: The color of the names, such as `0xE74C3C`.
            colors: The same for two colors or three.
            hoist: Whether its people have a group of their own in the
                list.
            mentionable: Whether everyone can mention it.
            icon: The bytes of a picture next to the names. Needs the
                feature `ROLE_ICONS`.
            unicode_emoji: A normal emoji instead of a picture.
            reason: The text for the server's audit log.

        Raises:
            ValueError: `color` and `colors` are both there, or one of
                them is no color.
        """
        return await self._ask(
            models.Role,
            "POST",
            f"/guilds/{values.number(guild_id)}/roles",
            json=values.given(
                name=name,
                permissions=values.permissions(permissions),
                colors=values.role_colors(color, colors),
                hoist=hoist,
                mentionable=mentionable,
                icon=values.picture(icon),
                unicode_emoji=unicode_emoji,
            ),
            reason=reason,
        )

    async def modify_guild_role(
        self,
        guild_id: int,
        role_id: int,
        *,
        name: models.Maybe[str | None] = msgspec.UNSET,
        permissions: models.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        color: models.Maybe[int | None] = msgspec.UNSET,
        colors: models.Maybe[models.RoleColors | None] = msgspec.UNSET,
        hoist: models.Maybe[bool | None] = msgspec.UNSET,
        mentionable: models.Maybe[bool | None] = msgspec.UNSET,
        icon: models.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: models.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Role:
        """Changes a role. What you leave out stays as it is.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.

        Args:
            guild_id: The server.
            role_id: The role.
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
        return await self._ask(
            models.Role,
            "PATCH",
            f"/guilds/{values.number(guild_id)}"
            f"/roles/{values.number(role_id)}",
            json=values.given(
                name=name,
                permissions=values.permissions(permissions),
                colors=values.role_colors(color, colors),
                hoist=hoist,
                mentionable=mentionable,
                icon=values.picture(icon),
                unicode_emoji=unicode_emoji,
            ),
            reason=reason,
        )

    async def modify_guild_role_positions(
        self,
        guild_id: int,
        *,
        positions: Sequence[models.RolePosition],
        reason: str | None = None,
    ) -> list[models.Role]:
        """Moves roles up or down, and returns all roles.

        A higher role has more power. The bot can only move those below
        its own.

        The bot needs the permission MANAGE_ROLES.

        Args:
            guild_id: The server.
            positions: Where each role goes. The others stay in their
                order.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            list[models.Role],
            "PATCH",
            f"/guilds/{values.number(guild_id)}/roles",
            json=positions,
            reason=reason,
        )

    async def delete_guild_role(
        self, guild_id: int, role_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a role for good, and everyone loses it.

        The bot needs the permission MANAGE_ROLES.
        """
        await self.request(
            "DELETE",
            f"/guilds/{values.number(guild_id)}"
            f"/roles/{values.number(role_id)}",
            reason=reason,
        )
