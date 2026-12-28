"""The calls about templates of servers."""

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import values


class TemplateMethods(base.Caller):
    """The calls about templates of servers."""

    async def get_guild_template(
        self, template_code: str
    ) -> models.GuildTemplate:
        """Returns a template, also one of another server."""
        return await self._ask(
            models.GuildTemplate,
            "GET",
            f"/guilds/templates/{values.part(template_code)}",
        )

    async def get_guild_templates(
        self, guild_id: int
    ) -> list[models.GuildTemplate]:
        """Returns the templates of a server.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            list[models.GuildTemplate],
            "GET",
            f"/guilds/{values.number(guild_id)}/templates",
        )

    async def create_guild_template(
        self,
        guild_id: int,
        *,
        name: str,
        description: models.Maybe[str | None] = msgspec.UNSET,
    ) -> models.GuildTemplate:
        """Makes a template of a server: its channels and its roles.

        Anyone with its code can start a new server like this one. A
        server can have only one template.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            name: Up to 100 characters.
            description: What it is for, up to 120 characters.
        """
        return await self._ask(
            models.GuildTemplate,
            "POST",
            f"/guilds/{values.number(guild_id)}/templates",
            json=values.given(name=name, description=description),
        )

    async def sync_guild_template(
        self, guild_id: int, template_code: str
    ) -> models.GuildTemplate:
        """Makes a template look like the server does now.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.GuildTemplate,
            "PUT",
            f"/guilds/{values.number(guild_id)}"
            f"/templates/{values.part(template_code)}",
        )

    async def modify_guild_template(
        self,
        guild_id: int,
        template_code: str,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        description: models.Maybe[str | None] = msgspec.UNSET,
    ) -> models.GuildTemplate:
        """Changes the name or the description of a template.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            template_code: The end of the link to the template.
            name: Up to 100 characters.
            description: What it is for, up to 120 characters. None
                removes it.
        """
        return await self._ask(
            models.GuildTemplate,
            "PATCH",
            f"/guilds/{values.number(guild_id)}"
            f"/templates/{values.part(template_code)}",
            json=values.given(name=name, description=description),
        )

    async def delete_guild_template(
        self, guild_id: int, template_code: str
    ) -> models.GuildTemplate:
        """Deletes a template for good, and returns it once more.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.GuildTemplate,
            "DELETE",
            f"/guilds/{values.number(guild_id)}"
            f"/templates/{values.part(template_code)}",
        )
