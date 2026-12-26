"""Services that a server is connected to."""

import datetime

from phobos.models.applications import applications
from phobos.models.applications import scopes as scopes_lib
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import guilds
from phobos.models.users import users


class IntegrationType(enums.OpenTextEnum):
    """What kind of service it is."""

    DISCORD = "discord"
    """An app, mostly with a bot."""

    TWITCH = "twitch"
    YOUTUBE = "youtube"
    GUILD_SUBSCRIPTION = "guild_subscription"
    """The role subscriptions that the server sells itself."""


class IntegrationExpireBehavior(enums.OpenEnum):
    """What happens to someone who no longer pays."""

    REMOVE_ROLE = 0
    KICK = 1


class IntegrationAccount(base.Model, frozen=True, kw_only=True):
    """The account on the other side, such as a Twitch channel."""

    id: str
    """What the other service calls it. Often this is no Discord ID."""

    name: str | None = None


class Integration(unique.Unique, frozen=True, kw_only=True):
    """A bot, or a service such as Twitch.

    The fields from `syncing` to `revoked` are only there for a service
    such as Twitch, and only in the list of a server or in an event.
    """

    name: str | None = None
    type: IntegrationType | None = None
    enabled: bool | None = None
    """None in the audit log and in someone's linked accounts."""

    account: IntegrationAccount | None = None
    user: users.User | None = None
    """Who added it. Old ones may not have it, and events never do."""

    syncing: bool | None = None
    role_id: snowflakes.Snowflake | None = None
    """What people get who pay on the other side."""

    enable_emoticons: bool | None = None
    """Whether the server gets the emojis too. Only Twitch has this."""

    expire_behavior: IntegrationExpireBehavior | None = None
    expire_grace_period: int | None = None
    """How many days Discord waits before it does that."""

    synced_at: datetime.datetime | None = None
    """When Discord last asked the other side who pays."""

    subscriber_count: int | None = None
    revoked: bool | None = None
    """Whether the other side no longer allows it."""

    application: applications.Application | None = None
    """The app, if this is one. Discord sends only a part of it."""

    application_id: snowflakes.Snowflake | None = None
    """The same app. Only the audit log has this."""

    scopes: tuple[scopes_lib.OAuth2Scope, ...] = ()
    """What the server allowed the app to do."""

    guild: guilds.Guild | None = None
    """The server. Only someone's linked accounts have it."""

    async def delete(self, *, reason: str | None = None) -> None:
        """Removes this service or this bot from the server.

        Its webhooks go too, and its bot is kicked.

        The bot needs the permission MANAGE_GUILD.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_guild_integration(
            self._server, self.id, reason=reason
        )
