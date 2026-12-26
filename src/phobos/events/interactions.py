"""People use what the bot offers, or decide who may."""

from collections.abc import Mapping

from phobos import errors
from phobos import models
from phobos import permissions as permissions_lib
from phobos.events import base


class InteractionCreate(models.Unique, base.Event, frozen=True, kw_only=True):
    """Someone used a command, a button, a menu or a form.

    The bot has three seconds to answer.
    """

    application_id: models.Snowflake
    type: models.InteractionType
    token: models.Secret
    """Whoever has it can answer. It works for 15 minutes."""

    data: models.InteractionData = models.InteractionData()
    guild_id: models.Snowflake | None = None
    guild: models.Guild | None = None
    """Only its ID and a few fields."""

    channel_id: models.Snowflake | None = None
    channel: models.Channel | None = None
    member: models.Member | None = None
    """The person in a server, with `permissions`. See `person` too."""

    user: models.User | None = None
    """The person in a direct message. See `person` too."""

    message: models.Message | None = None
    """The message with the button or the menu."""

    locale: models.Locale | None = None
    """The language of the person."""

    guild_locale: models.Locale | None = None
    """The language of the server. Only a community can choose it."""

    context: models.InteractionContextType | None = None
    """Where the person did it."""

    authorizing_integration_owners: Mapping[
        models.ApplicationIntegrationType, models.Snowflake
    ] = {}
    """Who installed the app: `GUILD_INSTALL` leads to the server, or to
    0 in a direct message. `USER_INSTALL` leads to a person.
    """

    entitlements: tuple[models.Entitlement, ...] = ()
    """What the person or the server has bought in the app."""

    attachment_size_limit: int | None = None
    """How many bytes a file in an answer can have."""

    version: int = 1
    """Always 1."""

    app_permissions: permissions_lib.Permissions = permissions_lib.Permissions(
        0
    )
    """What the bot may do in this channel."""

    @property
    def person(self) -> models.User:
        """Who did it, in a server or in a direct message.

        Raises:
            errors.DecodeError: Discord did not say. Only a `PING` has
                no person.
        """
        if self.user is not None:
            return self.user
        if self.member is not None and self.member.user is not None:
            return self.member.user
        raise errors.DecodeError("This interaction names no person.")


class ApplicationCommandPermissionsUpdate(
    models.GuildApplicationCommandPermissions,
    base.Event,
    frozen=True,
    kw_only=True,
):
    """A server changed who may use the commands of the bot.

    It is about one command, or about all if `is_for_all_commands` is
    true.
    """
