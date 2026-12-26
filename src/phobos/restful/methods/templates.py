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
        return models.decode(
            await self.request(
                "GET", f"/guilds/templates/{values.part(template_code)}"
            ),
            models.GuildTemplate,
        )

    async def get_guild_templates(
        self, guild_id: int
    ) -> list[models.GuildTemplate]:
        """Returns the templates of a server.

        The bot needs the permission MANAGE_GUILD.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/templates"),
            list[models.GuildTemplate],
        )

    async def create_guild_template(
        self,
        guild_id: int,
        *,
        name: str,
        description: values.Maybe[str | None] = msgspec.UNSET,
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
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/templates",
                json=values.given(name=name, description=description),
            ),
            models.GuildTemplate,
        )

    async def sync_guild_template(
        self, guild_id: int, template_code: str
    ) -> models.GuildTemplate:
        """Makes a template look like the server does now.

        The bot needs the permission MANAGE_GUILD.
        """
        return models.decode(
            await self.request(
                "PUT",
                f"/guilds/{guild_id:d}/templates/{values.part(template_code)}",
            ),
            models.GuildTemplate,
        )

    async def modify_guild_template(
        self,
        guild_id: int,
        template_code: str,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        description: values.Maybe[str | None] = msgspec.UNSET,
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
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/templates/{values.part(template_code)}",
                json=values.given(name=name, description=description),
            ),
            models.GuildTemplate,
        )

    async def delete_guild_template(
        self, guild_id: int, template_code: str
    ) -> models.GuildTemplate:
        """Deletes a template for good, and returns it once more.

        The bot needs the permission MANAGE_GUILD.
        """
        return models.decode(
            await self.request(
                "DELETE",
                f"/guilds/{guild_id:d}/templates/{values.part(template_code)}",
            ),
            models.GuildTemplate,
        )
