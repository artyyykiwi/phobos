"""Messages that appear, change or go away."""

from phobos import models
from phobos.events import base


class MessageEvent(base.Event):
    """Something happened to one message."""

    __slots__ = ()

    id: models.Snowflake
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None


class MessageCreate(models.Message, MessageEvent, frozen=True, kw_only=True):
    """Someone wrote a message. It has every field of a message."""

    guild_id: models.Snowflake | None = None
    member: models.Member | None = None


class MessageUpdate(models.Message, MessageEvent, frozen=True, kw_only=True):
    """A message changed. These are its new contents."""

    guild_id: models.Snowflake | None = None
    member: models.Member | None = None


class MessageDelete(models.Model, MessageEvent, frozen=True, kw_only=True):
    """A message is gone. Only its IDs are left."""

    id: models.Snowflake
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
