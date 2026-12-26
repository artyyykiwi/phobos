"""Channels that appear, change or go away."""

from phobos import models
from phobos.events import base


class ChannelEvent(base.Event):
    """Something happened to one channel."""

    __slots__ = ()

    id: models.Snowflake
    type: models.ChannelType
    name: str | None
    guild_id: models.Snowflake | None


class ChannelCreate(models.Channel, ChannelEvent, frozen=True, kw_only=True):
    """A channel is new."""


class ChannelUpdate(models.Channel, ChannelEvent, frozen=True, kw_only=True):
    """A channel changed."""


class ChannelDelete(models.Channel, ChannelEvent, frozen=True, kw_only=True):
    """A channel is gone. This is how it looked."""
