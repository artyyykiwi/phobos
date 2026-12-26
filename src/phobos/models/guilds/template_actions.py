"""What a bot can do with a template."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.guilds import templates
    from phobos.models.sending import inputs


class GuildTemplateActions(connected.Connected):
    """The methods of a template."""

    __slots__ = ()

    code: str
    source_guild_id: snowflakes.Snowflake | None

    async def sync(self) -> templates.GuildTemplate:
        """Makes this template look like the server does now.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._client.sync_guild_template(self._server, self.code)

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        description: inputs.Maybe[str | None] = msgspec.UNSET,
    ) -> templates.GuildTemplate:
        """Changes the name or the description of this template.

        The bot needs the permission MANAGE_GUILD.

        Args:
            name: Up to 100 characters.
            description: What it is for, up to 120 characters. None
                removes it.
        """
        return await self._client.modify_guild_template(
            self._server, self.code, name=name, description=description
        )

    async def delete(self) -> templates.GuildTemplate:
        """Deletes this template for good, and returns it once more.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._client.delete_guild_template(
            self._server, self.code
        )
