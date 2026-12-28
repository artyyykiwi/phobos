"""The calls about the commands of the bot."""

from collections.abc import Mapping, Sequence

import msgspec

from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import values


class CommandMethods(base.Caller):
    """The calls about the commands of the bot."""

    async def get_global_application_commands(
        self,
        application_id: int,
        *,
        with_localizations: models.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.ApplicationCommand]:
        """Returns the bot's commands that work in every server.

        Args:
            application_id: The ID of the bot's application.
            with_localizations: Whether to return the names in all
                languages, and not only in one.
        """
        return await self._ask(
            list[models.ApplicationCommand],
            "GET",
            f"/applications/{values.number(application_id)}/commands",
            query=values.given(with_localizations=with_localizations),
        )

    async def get_global_application_command(
        self, application_id: int, command_id: int
    ) -> models.ApplicationCommand:
        """Returns one of the commands that work in every server."""
        return await self._ask(
            models.ApplicationCommand,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/commands/{values.number(command_id)}",
        )

    async def create_global_application_command(
        self,
        application_id: int,
        *,
        name: str,
        type: models.Maybe[models.CommandType] = msgspec.UNSET,
        description: models.Maybe[str] = msgspec.UNSET,
        options: models.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: models.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool] = msgspec.UNSET,
        integration_types: models.Maybe[
            Sequence[models.ApplicationIntegrationType]
        ] = msgspec.UNSET,
        contexts: models.Maybe[
            Sequence[models.InteractionContextType]
        ] = msgspec.UNSET,
        handler: models.Maybe[
            models.EntryPointCommandHandlerType
        ] = msgspec.UNSET,
        name_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
    ) -> models.ApplicationCommand:
        """Adds a command that works in every server.

        It replaces a command of the same kind and name. Phobos itself
        uses `set_commands`, which removes old commands too.

        Args:
            application_id: The ID of the bot's application.
            name: Up to 32 characters. A slash command is in lower case.
            type: A slash command, or a right click on a person or a
                message. Without it, a slash command.
            description: Up to 100 characters. A slash command must have
                one, and a right click cannot.
            options: What the command asks for, up to 25. Required ones
                come first.
            default_member_permissions: What people need to use it in a
                server. None is for everyone, and `Permissions(0)` is
                only for administrators.
            nsfw: Whether it is only for adults.
            integration_types: Whether servers or people have it, after
                they installed the app.
            contexts: Where people can use it, such as in a server or in
                direct messages.
            handler: Who opens the activity of the app. Only for
                `PRIMARY_ENTRY_POINT`.
            name_localizations: The name in other languages, such as
                `{models.Locale.GERMAN: 'würfeln'}`.
            description_localizations: The description in other
                languages, like the names.
        """
        return await self._ask(
            models.ApplicationCommand,
            "POST",
            f"/applications/{values.number(application_id)}/commands",
            json=values.given(
                name=name,
                type=type,
                description=description,
                options=options,
                default_member_permissions=values.permissions(
                    default_member_permissions
                ),
                nsfw=nsfw,
                integration_types=integration_types,
                contexts=contexts,
                handler=handler,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
            ),
        )

    async def edit_global_application_command(
        self,
        application_id: int,
        command_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        description: models.Maybe[str] = msgspec.UNSET,
        options: models.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: models.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool] = msgspec.UNSET,
        integration_types: models.Maybe[
            Sequence[models.ApplicationIntegrationType]
        ] = msgspec.UNSET,
        contexts: models.Maybe[
            Sequence[models.InteractionContextType]
        ] = msgspec.UNSET,
        handler: models.Maybe[
            models.EntryPointCommandHandlerType
        ] = msgspec.UNSET,
        name_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
    ) -> models.ApplicationCommand:
        """Changes a command that works in every server.

        What you leave out stays as it is.

        Args:
            application_id: The ID of the bot's application.
            command_id: The command.
            name: Up to 32 characters. A slash command is in lower case.
            description: Up to 100 characters. A right click cannot have
                one.
            options: What the command asks for, up to 25. This replaces
                the old list.
            default_member_permissions: What people need to use it in a
                server. None is for everyone, and `Permissions(0)` is
                only for administrators.
            nsfw: Whether it is only for adults.
            integration_types: Whether servers or people have it, after
                they installed the app.
            contexts: Where people can use it, such as in a server or in
                direct messages.
            handler: Who opens the activity of the app. Only for
                `PRIMARY_ENTRY_POINT`.
            name_localizations: The name in other languages, such as
                `{models.Locale.GERMAN: 'würfeln'}`.
            description_localizations: The description in other
                languages, like the names.
        """
        return await self._ask(
            models.ApplicationCommand,
            "PATCH",
            f"/applications/{values.number(application_id)}"
            f"/commands/{values.number(command_id)}",
            json=values.given(
                name=name,
                description=description,
                options=options,
                default_member_permissions=values.permissions(
                    default_member_permissions
                ),
                nsfw=nsfw,
                integration_types=integration_types,
                contexts=contexts,
                handler=handler,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
            ),
        )

    async def delete_global_application_command(
        self, application_id: int, command_id: int
    ) -> None:
        """Deletes a command that works in every server.

        What servers decided about its permissions is lost too.
        """
        await self.request(
            "DELETE",
            f"/applications/{values.number(application_id)}"
            f"/commands/{values.number(command_id)}",
        )

    async def get_guild_application_commands(
        self,
        application_id: int,
        guild_id: int,
        *,
        with_localizations: models.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.ApplicationCommand]:
        """Returns the bot's commands that work in one server.

        Args:
            application_id: The ID of the bot's application.
            guild_id: The server.
            with_localizations: Whether to return the names in all
                languages, and not only in one.
        """
        return await self._ask(
            list[models.ApplicationCommand],
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}/commands",
            query=values.given(with_localizations=with_localizations),
        )

    async def get_guild_application_command(
        self, application_id: int, guild_id: int, command_id: int
    ) -> models.ApplicationCommand:
        """Returns one of the commands that work in one server."""
        return await self._ask(
            models.ApplicationCommand,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            f"/commands/{values.number(command_id)}",
        )

    async def create_guild_application_command(
        self,
        application_id: int,
        guild_id: int,
        *,
        name: str,
        type: models.Maybe[models.CommandType] = msgspec.UNSET,
        description: models.Maybe[str] = msgspec.UNSET,
        options: models.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: models.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool] = msgspec.UNSET,
        name_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
    ) -> models.ApplicationCommand:
        """Adds a command that works in one server.

        It replaces a command of the same kind and name. Phobos itself
        uses `set_commands`, which removes old commands too.

        Args:
            application_id: The ID of the bot's application.
            guild_id: The server.
            name: Up to 32 characters. A slash command is in lower case.
            type: A slash command, or a right click on a person or a
                message. Without it, a slash command.
            description: Up to 100 characters. A slash command must have
                one, and a right click cannot.
            options: What the command asks for, up to 25. Required ones
                come first.
            default_member_permissions: What people need to use it in a
                server. None is for everyone, and `Permissions(0)` is
                only for administrators.
            nsfw: Whether it is only for adults.
            name_localizations: The name in other languages, such as
                `{models.Locale.GERMAN: 'würfeln'}`.
            description_localizations: The description in other
                languages, like the names.
        """
        return await self._ask(
            models.ApplicationCommand,
            "POST",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}/commands",
            json=values.given(
                name=name,
                type=type,
                description=description,
                options=options,
                default_member_permissions=values.permissions(
                    default_member_permissions
                ),
                nsfw=nsfw,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
            ),
        )

    async def edit_guild_application_command(
        self,
        application_id: int,
        guild_id: int,
        command_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        description: models.Maybe[str] = msgspec.UNSET,
        options: models.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: models.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool] = msgspec.UNSET,
        name_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: models.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
    ) -> models.ApplicationCommand:
        """Changes a command that works in one server.

        What you leave out stays as it is.

        Args:
            application_id: The ID of the bot's application.
            guild_id: The server.
            command_id: The command.
            name: Up to 32 characters. A slash command is in lower case.
            description: Up to 100 characters. A right click cannot have
                one.
            options: What the command asks for, up to 25. This replaces
                the old list.
            default_member_permissions: What people need to use it in a
                server. None is for everyone, and `Permissions(0)` is
                only for administrators.
            nsfw: Whether it is only for adults.
            name_localizations: The name in other languages, such as
                `{models.Locale.GERMAN: 'würfeln'}`.
            description_localizations: The description in other
                languages, like the names.
        """
        return await self._ask(
            models.ApplicationCommand,
            "PATCH",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            f"/commands/{values.number(command_id)}",
            json=values.given(
                name=name,
                description=description,
                options=options,
                default_member_permissions=values.permissions(
                    default_member_permissions
                ),
                nsfw=nsfw,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
            ),
        )

    async def delete_guild_application_command(
        self, application_id: int, guild_id: int, command_id: int
    ) -> None:
        """Deletes a command that works in one server.

        What servers decided about its permissions is lost too.
        """
        await self.request(
            "DELETE",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            f"/commands/{values.number(command_id)}",
        )

    async def bulk_overwrite_guild_application_commands(
        self,
        application_id: int,
        guild_id: int,
        *,
        commands: Sequence[models.ApplicationCommand],
    ) -> list[models.ApplicationCommand]:
        """Replaces all commands that work only in one server.

        `set_commands` does it for the commands that work everywhere.

        Args:
            application_id: The ID of the bot's application.
            guild_id: The server.
            commands: The new commands. An empty list deletes all old
                ones.
        """
        return await self._ask(
            list[models.ApplicationCommand],
            "PUT",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}/commands",
            json=values.permissions(commands),
        )

    async def get_guild_application_command_permissions(
        self, application_id: int, guild_id: int
    ) -> list[models.GuildApplicationCommandPermissions]:
        """Returns who may use the bot's commands in a server.

        Commands that nobody changed are missing.
        """
        return await self._ask(
            list[models.GuildApplicationCommandPermissions],
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            "/commands/permissions",
        )

    async def get_application_command_permissions(
        self, application_id: int, guild_id: int, command_id: int
    ) -> models.GuildApplicationCommandPermissions:
        """Returns who may use one of the bot's commands in a server.

        If nobody changed that, this raises `errors.NotFoundError`.
        """
        return await self._ask(
            models.GuildApplicationCommandPermissions,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            f"/commands/{values.number(command_id)}/permissions",
        )
