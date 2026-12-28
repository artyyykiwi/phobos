"""Commands, where people can use them, and who may.

A bot sends the same `ApplicationCommand` to Discord that it gets back.
"""

from collections.abc import Mapping
import datetime
from typing import override

import msgspec

from phobos import permissions as permissions_lib
from phobos.models.applications import applications
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import locales
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.channels import channels


class CommandType(enums.OpenEnum):
    """How people reach a command."""

    CHAT_INPUT = 1
    """They write a slash."""

    USER = 2
    """They click on a person with the right button."""

    MESSAGE = 3
    """They click on a message with the right button."""

    PRIMARY_ENTRY_POINT = 4
    """They open the activity of the app. An app has only one."""


class OptionType(enums.OpenEnum):
    """What people can enter for an option."""

    SUB_COMMAND = 1
    SUB_COMMAND_GROUP = 2
    STRING = 3
    INTEGER = 4
    """A whole number from -2**53 + 1 to 2**53 - 1."""

    BOOLEAN = 5
    USER = 6
    CHANNEL = 7
    """Also a category, unless `channel_types` says something else."""

    ROLE = 8
    MENTIONABLE = 9
    """A person or a role."""

    NUMBER = 10
    """It may have decimals. From -2**53 to 2**53."""

    ATTACHMENT = 11


class EntryPointCommandHandlerType(enums.OpenEnum):
    """Who answers when someone opens the activity of an app."""

    APP_HANDLER = 1
    """The bot, as with every other command."""

    DISCORD_LAUNCH_ACTIVITY = 2
    """Discord. It starts the activity and writes a message about it."""


class InteractionContextType(enums.OpenEnum):
    """Where people use something that belongs to a bot."""

    GUILD = 0
    """In a server."""

    BOT_DM = 1
    """In their direct messages with the bot."""

    PRIVATE_CHANNEL = 2
    """In direct messages and groups with other people.

    It needs a command that is installed for a person.
    """


class CommandChoice[T: str | int | float](
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One of the values that people can pick."""

    name: str
    """What people see, 1 to 100 characters."""

    name_localizations: Mapping[locales.Locale, str] | None = None
    """The name in other languages."""

    name_localized: str | None = None
    """The name in one language, when you list the commands."""

    value: T
    """What the command gets. Text has up to 100 characters."""


class CommandOption(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """One thing that a command asks for."""

    type: OptionType
    name: str
    """1 to 32 characters, in lower case."""

    name_localizations: Mapping[locales.Locale, str] | None = None
    """The name in other languages."""

    name_localized: str | None = None
    """The name in one language, when you list the commands."""

    description: str
    """1 to 100 characters."""

    description_localizations: Mapping[locales.Locale, str] | None = None
    """The description in other languages."""

    description_localized: str | None = None
    """The description in one language, like `name_localized`."""

    required: bool = False
    choices: tuple[CommandChoice[str | int | float], ...] = ()
    """Up to 25. If there are any, people cannot enter anything else."""

    options: tuple["CommandOption", ...] = ()
    """What is inside, if this is a group or one of its commands."""

    channel_types: tuple[channels.ChannelType, ...] = ()
    """Which kinds of channels to show. Empty means all."""

    min_value: int | float | None = None
    max_value: int | float | None = None
    min_length: int | None = None
    """For text, 0 to 6000."""

    max_length: int | None = None
    """For text, 1 to 6000."""

    autocomplete: bool = False
    """Whether the bot suggests values while someone types.

    People can still enter something else. It does not go together with
    `choices`.
    """

    file_types: tuple[str, ...] = ()
    """Up to ten of `image`, `video`, `audio` or endings such as `.pdf`.

    Empty means all. Discord looks only at the name of a file, so it can
    still be something else.
    """


class ApplicationCommand(
    mentions.Mentionable,
    base.Model,
    frozen=True,
    kw_only=True,
    omit_defaults=True,
):
    """One command of a bot. It has a slash, or it is a right click."""

    id: snowflakes.Snowflake | None = None
    """None as long as Discord does not know the command."""

    type: CommandType = msgspec.field(
        default_factory=lambda: CommandType.CHAT_INPUT
    )
    application_id: snowflakes.Snowflake | None = None
    guild_id: snowflakes.Snowflake | None = None
    """None if the command works in every server."""

    name: str
    """1 to 32 characters. A slash command is in lower case."""

    name_localizations: Mapping[locales.Locale, str] | None = None
    """The name in other languages.

    A list of all commands only has them if you ask for them. If not,
    it has `name_localized`.
    """

    name_localized: str | None = None
    """The name in one language, when you list the commands."""

    description: str = ""
    """1 to 100 characters. A right click cannot have one."""

    description_localizations: Mapping[locales.Locale, str] | None = None
    """The description in other languages."""

    description_localized: str | None = None
    """The description in one language, like `name_localized`."""

    options: tuple[CommandOption, ...] = ()
    """What the command asks for, up to 25. Required ones come first."""

    default_member_permissions: permissions_lib.Permissions | None = None
    """What people need to use it in a server.

    None means that everyone can use it. `Permissions(0)` means that
    only administrators can. Every server can change this.
    """

    dm_permission: bool | None = None
    """Old. `contexts` says it better."""

    default_permission: bool | None = None
    """Old. `default_member_permissions` says it better."""

    nsfw: bool = False
    """Whether it is only for adults."""

    integration_types: tuple[applications.ApplicationIntegrationType, ...] = ()
    """Whether servers or people have it, after they installed the app.

    Empty means what the settings of the app say. The command of a
    single server never has this.
    """

    contexts: tuple[InteractionContextType, ...] | None = None
    """Where people can use it. Name at least one place, or use None.

    None means that nobody chose. Then it works everywhere, except in
    direct messages with the bot if `dm_permission` is False. The
    command of a single server never has this. It only works there.
    """

    version: snowflakes.Snowflake | None = None
    """Changes with every larger change of the command."""

    handler: EntryPointCommandHandlerType | None = None
    """Only for the command that opens the activity of the app."""

    @property
    @override
    def mention(self) -> str | None:
        """Text that becomes a link to this command in a message.

        Only a slash command that Discord knows has one. For a command
        in a group, write the whole name: `</group command:id>`.
        """
        if self.type != CommandType.CHAT_INPUT or self.id is None:
            return None
        return f"</{self.name}:{int(self.id)}>"

    @property
    def created_at(self) -> datetime.datetime | None:
        """When Discord got it. None if it was never there."""
        return self.id.created_at if self.id else None

    @override
    def _describe(self) -> str:
        is_slash = self.type == CommandType.CHAT_INPUT
        return f"/{self.name}" if is_slash else self.name


class ApplicationCommandPermissionType(enums.OpenEnum):
    """For whom or where a server changed a command."""

    ROLE = 1
    USER = 2
    CHANNEL = 3


class ApplicationCommandPermissions(base.Model, frozen=True, kw_only=True):
    """Allows or forbids a command for one role, person or channel."""

    id: snowflakes.Snowflake
    """A role, a person or a channel.

    The ID of the server means everyone. One less than that means every
    channel.
    """

    type: ApplicationCommandPermissionType | None = None
    permission: bool = False
    """Whether it is allowed."""


class GuildApplicationCommandPermissions(
    base.Model, frozen=True, kw_only=True
):
    """Who may use a command in one server, and where."""

    id: snowflakes.Snowflake
    """The command, or the app itself. See `is_for_all_commands`."""

    application_id: snowflakes.Snowflake | None = None
    guild_id: snowflakes.Snowflake | None = None
    permissions: tuple[ApplicationCommandPermissions, ...] = ()
    """Up to 100."""

    @property
    def is_for_all_commands(self) -> bool:
        """Whether this is about the whole app, and not one command.

        It counts for every command without settings of its own.
        """
        return self.id == self.application_id


# This is not in `interactions`, because messages need it, and that file
# needs messages.
class InteractionType(enums.OpenEnum):
    """What someone did."""

    PING = 1
    """Nothing. Discord looks whether a web server is there."""

    APPLICATION_COMMAND = 2
    MESSAGE_COMPONENT = 3
    """They clicked a button, or picked from a menu."""

    APPLICATION_COMMAND_AUTOCOMPLETE = 4
    """They type, and want suggestions."""

    MODAL_SUBMIT = 5
    """They sent a form."""

    SOCIAL_LAYER_SKU_PURCHASE_ELIGIBILITY = 6
    """Nothing yet. Discord asks a game if they may buy something."""
