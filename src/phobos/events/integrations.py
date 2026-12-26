"""Bots, services and webhooks that a server is connected to."""

from phobos import models
from phobos.events import base


class IntegrationEvent(base.Event):
    """Something happened to one integration, such as a bot.

    These events need the intent `GUILD_INTEGRATIONS`.
    """

    __slots__ = ()

    id: models.Snowflake
    guild_id: models.Snowflake


class IntegrationCreate(
    models.Integration, IntegrationEvent, frozen=True, kw_only=True
):
    """A server has a new integration. `user` is always None."""

    guild_id: models.Snowflake


class IntegrationUpdate(
    models.Integration, IntegrationEvent, frozen=True, kw_only=True
):
    """An integration changed. `user` is always None."""

    guild_id: models.Snowflake


class IntegrationDelete(
    models.Model, IntegrationEvent, frozen=True, kw_only=True
):
    """An integration is gone. Only its IDs are left."""

    id: models.Snowflake
    guild_id: models.Snowflake
    application_id: models.Snowflake | None = None
    """The app, if it was one."""


class GuildIntegrationsUpdate(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Something about the integrations of a server changed.

    It names only the server, so `IntegrationEvent` tells more. It needs
    the intent `GUILD_INTEGRATIONS`.
    """

    guild_id: models.Snowflake


class WebhooksUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """A webhook of a channel is new, changed or gone.

    Discord does not say which one. It needs the intent
    `GUILD_WEBHOOKS`.
    """

    guild_id: models.Snowflake
    channel_id: models.Snowflake
