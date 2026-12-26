"""Channels and threads that appear, change or go away."""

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


class ThreadEvent(base.Event):
    """Something happened to one thread."""

    __slots__ = ()

    id: models.Snowflake
    type: models.ChannelType
    guild_id: models.Snowflake | None
    parent_id: models.Snowflake | None


class ThreadCreate(models.Channel, ThreadEvent, frozen=True, kw_only=True):
    """A thread is new, or the bot was added to it."""

    newly_created: bool = False


class ThreadUpdate(models.Channel, ThreadEvent, frozen=True, kw_only=True):
    """A thread changed. Being archived is such a change."""


class ThreadDelete(models.Model, ThreadEvent, frozen=True, kw_only=True):
    """A thread is gone. Discord does not say how it looked."""

    id: models.Snowflake
    type: models.ChannelType = models.ChannelType.PUBLIC_THREAD
    guild_id: models.Snowflake | None = None
    parent_id: models.Snowflake | None = None


class ThreadListSync(models.Model, base.Event, frozen=True, kw_only=True):
    """The bot may see more channels now. These are their threads."""

    guild_id: models.Snowflake
    channel_ids: tuple[models.Snowflake, ...] | None = None
    """The channels that are meant, also those without a thread. `None`
    stands for the whole server.
    """

    threads: tuple[models.Channel, ...] = ()
    """Every thread in them that is not archived."""

    members: tuple[models.ThreadMember, ...] = ()
    """The bot itself, once for each of these threads that it is in."""
