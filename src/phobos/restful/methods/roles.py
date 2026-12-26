"""The calls about the roles of a server."""

from collections.abc import Sequence

import msgspec

from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import inputs
from phobos.restful import values


class RoleMethods(base.Caller):
    """The calls about the roles of a server."""

    async def get_guild_roles(self, guild_id: int) -> list[models.Role]:
        """Returns all roles of a server."""
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/roles"),
            list[models.Role],
        )

    async def get_guild_role(self, guild_id: int, role_id: int) -> models.Role:
        """Returns one role of a server."""
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/roles/{role_id:d}"
            ),
            models.Role,
        )

    async def get_guild_role_member_counts(
        self, guild_id: int
    ) -> dict[models.Snowflake, int]:
        """Returns how many people have each role, by its ID.

        The role that everyone has is not in it.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/roles/member-counts"
            ),
            dict[models.Snowflake, int],
        )

    async def get_guild_role_permissions(
        self, guild_id: int, role_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a role allows in a server.

        What everyone may do is in it too.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/permissions/role/{role_id:d}"
            ),
            models.ComputedPermissions,
        ).permissions

    async def create_guild_role(
        self,
        guild_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        permissions: values.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        colors: values.Maybe[models.RoleColors] = msgspec.UNSET,
        hoist: values.Maybe[bool] = msgspec.UNSET,
        mentionable: values.Maybe[bool] = msgspec.UNSET,
        icon: values.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: values.Maybe[str | None] = msgspec.UNSET,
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
            colors: The color of the names, or several.
            hoist: Whether its people have a group of their own in the
                list.
            mentionable: Whether everyone can mention it.
            icon: The bytes of a picture next to the names. Needs the
                feature `ROLE_ICONS`.
            unicode_emoji: A normal emoji instead of a picture.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/roles",
                json=values.given(
                    name=name,
                    permissions=permissions,
                    colors=colors,
                    hoist=hoist,
                    mentionable=mentionable,
                    icon=values.picture(icon),
                    unicode_emoji=unicode_emoji,
                ),
                reason=reason,
            ),
            models.Role,
        )

    async def modify_guild_role(
        self,
        guild_id: int,
        role_id: int,
        *,
        name: values.Maybe[str | None] = msgspec.UNSET,
        permissions: values.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        colors: values.Maybe[models.RoleColors | None] = msgspec.UNSET,
        hoist: values.Maybe[bool | None] = msgspec.UNSET,
        mentionable: values.Maybe[bool | None] = msgspec.UNSET,
        icon: values.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: values.Maybe[str | None] = msgspec.UNSET,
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
            colors: The color of the names, or several.
            hoist: Whether its people have a group of their own in the
                list.
            mentionable: Whether everyone can mention it.
            icon: The bytes of a picture next to the names. None removes
                it. Needs the feature `ROLE_ICONS`.
            unicode_emoji: A normal emoji instead of a picture. None
                removes it.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/roles/{role_id:d}",
                json=values.given(
                    name=name,
                    permissions=permissions,
                    colors=colors,
                    hoist=hoist,
                    mentionable=mentionable,
                    icon=values.picture(icon),
                    unicode_emoji=unicode_emoji,
                ),
                reason=reason,
            ),
            models.Role,
        )

    async def modify_guild_role_positions(
        self,
        guild_id: int,
        *,
        positions: Sequence[inputs.RolePosition],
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
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/roles",
                json=positions,
                reason=reason,
            ),
            list[models.Role],
        )

    async def delete_guild_role(
        self, guild_id: int, role_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a role for good, and everyone loses it.

        The bot needs the permission MANAGE_ROLES.
        """
        await self.request(
            "DELETE", f"/guilds/{guild_id:d}/roles/{role_id:d}", reason=reason
        )
