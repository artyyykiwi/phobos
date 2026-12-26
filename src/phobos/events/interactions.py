"""People use what the bot offers."""

from phobos import errors
from phobos import models
from phobos import permissions as permissions_lib
from phobos.events import base


class InteractionCreate(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone used a command, a button, a menu or a form.

    The bot has three seconds to answer.
    """

    id: models.Snowflake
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

    locale: str | None = None
    """The language of the person, such as `en-US`."""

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
