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
        with_localizations: values.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.ApplicationCommand]:
        """Returns the bot's commands that work in every server.

        Args:
            application_id: The ID of the bot's application.
            with_localizations: Whether to return the names in all
                languages, and not only in one.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/commands",
                query=values.given(with_localizations=with_localizations),
            ),
            list[models.ApplicationCommand],
        )

    async def get_global_application_command(
        self, application_id: int, command_id: int
    ) -> models.ApplicationCommand:
        """Returns one of the commands that work in every server."""
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/commands/{command_id:d}",
            ),
            models.ApplicationCommand,
        )

    async def create_global_application_command(
        self,
        application_id: int,
        *,
        name: str,
        type: values.Maybe[models.CommandType] = msgspec.UNSET,
        description: values.Maybe[str] = msgspec.UNSET,
        options: values.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: values.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: values.Maybe[bool] = msgspec.UNSET,
        integration_types: values.Maybe[
            Sequence[models.ApplicationIntegrationType]
        ] = msgspec.UNSET,
        contexts: values.Maybe[
            Sequence[models.InteractionContextType]
        ] = msgspec.UNSET,
        handler: values.Maybe[
            models.EntryPointCommandHandlerType
        ] = msgspec.UNSET,
        name_localizations: values.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: values.Maybe[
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
        return models.decode(
            await self.request(
                "POST",
                f"/applications/{application_id:d}/commands",
                json=values.given(
                    name=name,
                    type=type,
                    description=description,
                    options=options,
                    default_member_permissions=default_member_permissions,
                    nsfw=nsfw,
                    integration_types=integration_types,
                    contexts=contexts,
                    handler=handler,
                    name_localizations=name_localizations,
                    description_localizations=description_localizations,
                ),
            ),
            models.ApplicationCommand,
        )

    async def edit_global_application_command(
        self,
        application_id: int,
        command_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        description: values.Maybe[str] = msgspec.UNSET,
        options: values.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: values.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: values.Maybe[bool] = msgspec.UNSET,
        integration_types: values.Maybe[
            Sequence[models.ApplicationIntegrationType]
        ] = msgspec.UNSET,
        contexts: values.Maybe[
            Sequence[models.InteractionContextType]
        ] = msgspec.UNSET,
        handler: values.Maybe[
            models.EntryPointCommandHandlerType
        ] = msgspec.UNSET,
        name_localizations: values.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: values.Maybe[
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
        return models.decode(
            await self.request(
                "PATCH",
                f"/applications/{application_id:d}/commands/{command_id:d}",
                json=values.given(
                    name=name,
                    description=description,
                    options=options,
                    default_member_permissions=default_member_permissions,
                    nsfw=nsfw,
                    integration_types=integration_types,
                    contexts=contexts,
                    handler=handler,
                    name_localizations=name_localizations,
                    description_localizations=description_localizations,
                ),
            ),
            models.ApplicationCommand,
        )

    async def delete_global_application_command(
        self, application_id: int, command_id: int
    ) -> None:
        """Deletes a command that works in every server.

        What servers decided about its permissions is lost too.
        """
        await self.request(
            "DELETE",
            f"/applications/{application_id:d}/commands/{command_id:d}",
        )

    async def get_guild_application_commands(
        self,
        application_id: int,
        guild_id: int,
        *,
        with_localizations: values.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.ApplicationCommand]:
        """Returns the bot's commands that work in one server.

        Args:
            application_id: The ID of the bot's application.
            guild_id: The server.
            with_localizations: Whether to return the names in all
                languages, and not only in one.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                "/commands",
                query=values.given(with_localizations=with_localizations),
            ),
            list[models.ApplicationCommand],
        )

    async def get_guild_application_command(
        self, application_id: int, guild_id: int, command_id: int
    ) -> models.ApplicationCommand:
        """Returns one of the commands that work in one server."""
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                f"/commands/{command_id:d}",
            ),
            models.ApplicationCommand,
        )

    async def create_guild_application_command(
        self,
        application_id: int,
        guild_id: int,
        *,
        name: str,
        type: values.Maybe[models.CommandType] = msgspec.UNSET,
        description: values.Maybe[str] = msgspec.UNSET,
        options: values.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: values.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: values.Maybe[bool] = msgspec.UNSET,
        name_localizations: values.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: values.Maybe[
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
        return models.decode(
            await self.request(
                "POST",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                "/commands",
                json=values.given(
                    name=name,
                    type=type,
                    description=description,
                    options=options,
                    default_member_permissions=default_member_permissions,
                    nsfw=nsfw,
                    name_localizations=name_localizations,
                    description_localizations=description_localizations,
                ),
            ),
            models.ApplicationCommand,
        )

    async def edit_guild_application_command(
        self,
        application_id: int,
        guild_id: int,
        command_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        description: values.Maybe[str] = msgspec.UNSET,
        options: values.Maybe[Sequence[models.CommandOption]] = msgspec.UNSET,
        default_member_permissions: values.Maybe[
            permissions_lib.Permissions | None
        ] = msgspec.UNSET,
        nsfw: values.Maybe[bool] = msgspec.UNSET,
        name_localizations: values.Maybe[
            Mapping[models.Locale, str] | None
        ] = msgspec.UNSET,
        description_localizations: values.Maybe[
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
        return models.decode(
            await self.request(
                "PATCH",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                f"/commands/{command_id:d}",
                json=values.given(
                    name=name,
                    description=description,
                    options=options,
                    default_member_permissions=default_member_permissions,
                    nsfw=nsfw,
                    name_localizations=name_localizations,
                    description_localizations=description_localizations,
                ),
            ),
            models.ApplicationCommand,
        )

    async def delete_guild_application_command(
        self, application_id: int, guild_id: int, command_id: int
    ) -> None:
        """Deletes a command that works in one server.

        What servers decided about its permissions is lost too.
        """
        await self.request(
            "DELETE",
            f"/applications/{application_id:d}/guilds/{guild_id:d}"
            f"/commands/{command_id:d}",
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
        return models.decode(
            await self.request(
                "PUT",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                "/commands",
                json=commands,
            ),
            list[models.ApplicationCommand],
        )

    async def get_guild_application_command_permissions(
        self, application_id: int, guild_id: int
    ) -> list[models.GuildApplicationCommandPermissions]:
        """Returns who may use the bot's commands in a server.

        Commands that nobody changed are missing.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                "/commands/permissions",
            ),
            list[models.GuildApplicationCommandPermissions],
        )

    async def get_application_command_permissions(
        self, application_id: int, guild_id: int, command_id: int
    ) -> models.GuildApplicationCommandPermissions:
        """Returns who may use one of the bot's commands in a server.

        If nobody changed that, this raises `errors.NotFoundError`.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/guilds/{guild_id:d}"
                f"/commands/{command_id:d}/permissions",
            ),
            models.GuildApplicationCommandPermissions,
        )
