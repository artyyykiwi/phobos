"""Addresses that post messages into a channel."""

from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import secrets
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels
from phobos.models.channels import webhook_actions
from phobos.models.guilds import guilds
from phobos.models.users import users


class WebhookType(enums.OpenEnum):
    """Who posts with a webhook."""

    INCOMING = 1
    """Everyone who knows its token."""

    CHANNEL_FOLLOWER = 2
    """Discord. It brings the news from a channel that this one
    follows.
    """

    APPLICATION = 3
    """An app that answers interactions."""


class Webhook(
    webhook_actions.WebhookActions, unique.Unique, frozen=True, kw_only=True
):
    """An address that posts messages into a channel."""

    type: WebhookType | None = None
    guild_id: snowflakes.Snowflake | None = None
    channel_id: snowflakes.Snowflake | None = None
    """Where its messages go. The webhook of an app has no channel."""

    user: users.User | None = None
    """Who made it. None when you ask with the token of the webhook and
    not as a bot.
    """

    name: str | None = None
    """The author that its messages show, if they do not bring another
    name.
    """

    avatar: str | None = None
    """The name of the picture. `avatar_url` is the whole address."""

    token: secrets.Secret | None = None
    """Whoever has it can post here, and even delete the webhook. Only
    an `INCOMING` webhook has one.
    """

    application_id: snowflakes.Snowflake | None = None
    """The app that made it. None if a person did."""

    source_guild: guilds.Guild | None = None
    """The server that a `CHANNEL_FOLLOWER` gets its news from. None if
    whoever made the webhook is no longer in that server.
    """

    source_channel: channels.Channel | None = None
    """The channel that it gets its news from. Discord sends only the ID
    and the name, so do not trust its `type`.
    """

    url: secrets.Secret | None = None
    """The whole address with the token in it. Discord sends it when
    someone gave your app a webhook through OAuth2.
    """

    def __post_init__(self) -> None:
        """Says that the news come from another server."""
        super().__post_init__()
        source = self.source_guild.id if self.source_guild else None
        connected.move((self.source_guild, self.source_channel), source)

    @property
    def avatar_url(self) -> str | None:
        """The picture that its messages show, if it has its own."""
        if self.avatar is None:
            return None
        return images.find_image(f"avatars/{int(self.id)}", self.avatar)
