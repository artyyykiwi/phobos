"""Channels and threads that appear, change or go away."""

import datetime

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


class ChannelUpdate(
    models.Channel, ChannelEvent, frozen=True, kw_only=True, weakref=True
):
    """A channel changed."""


class ChannelDelete(
    models.Channel, ChannelEvent, frozen=True, kw_only=True, weakref=True
):
    """A channel is gone. This is how it looked."""


class ChannelPinsUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone pinned a message, or took a pin away.

    Discord does not say which message it is. Nothing comes when a
    message with a pin is deleted. It needs the intent `GUILDS`, or
    `DIRECT_MESSAGES` for direct messages.
    """

    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    last_pin_timestamp: datetime.datetime | None = None
    """The time of the newest pin. None if there is no pin."""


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


class ThreadUpdate(
    models.Channel, ThreadEvent, frozen=True, kw_only=True, weakref=True
):
    """A thread changed. Being archived is such a change."""


class ThreadDelete(
    models.Model, ThreadEvent, frozen=True, kw_only=True, weakref=True
):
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


class ThreadMemberUpdate(
    models.ThreadMember, base.Event, frozen=True, kw_only=True
):
    """The bot is in this thread, or its own entry there changed.

    It is never about anyone else. Few bots need it. It needs the intent
    `GUILDS`.
    """

    guild_id: models.Snowflake


class ThreadMembersUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """People joined or left a thread.

    Without the privileged intent `GUILD_MEMBERS`, it comes only when
    the bot itself joined or left.
    """

    id: models.Snowflake
    """The thread."""

    guild_id: models.Snowflake
    member_count: int | None = None
    """About how many people are in it now. It stops at 50."""

    added_members: tuple[models.ThreadMember, ...] = ()
    """Who joined, with `member` and maybe `presence`."""

    removed_member_ids: tuple[models.Snowflake, ...] = ()
    """Who left, or was removed."""
