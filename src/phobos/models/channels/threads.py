"""Threads, and the people in them."""

import datetime

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.guilds import members
from phobos.models.users import presences


class ThreadAutoArchiveDuration(enums.OpenEnum):
    """How many quiet minutes a thread stays in the list of channels."""

    ONE_HOUR = 60
    ONE_DAY = 1_440
    THREE_DAY = 4_320
    SEVEN_DAY = 10_080


class ThreadMetadata(base.Model, frozen=True, kw_only=True):
    """What only a thread has."""

    archived: bool = False
    """Whether it is put away. A new message brings it back."""

    auto_archive_duration: ThreadAutoArchiveDuration | None = None
    archive_timestamp: datetime.datetime | None = None
    """When it was started, put away or brought back, whatever was last.
    Changing `auto_archive_duration` counts too.
    """

    locked: bool = False
    """Whether only those with the right to manage threads can write in
    it and bring it back.
    """

    invitable: bool | None = None
    """Whether everyone in it may bring others. Only a private thread
    has this.
    """

    create_timestamp: datetime.datetime | None = None
    """None for a thread from before 9 January 2022. Its ID can be
    older than the thread, because it may be the ID of a message.
    """


class ThreadMember(base.Model, frozen=True, kw_only=True):
    """Someone who follows a thread."""

    id: snowflakes.Snowflake | None = None
    """The thread, not the person."""

    user_id: snowflakes.Snowflake | None = None
    """None, like `id`, in the threads of a `GuildCreate`. There it is
    always the bot itself.
    """

    join_timestamp: datetime.datetime | None = None
    flags: int = 0
    """What they chose about notifications. Discord does not explain
    the bits.
    """

    member: members.Member | None = None
    """Only if you ask for it, and when an event says who joined."""

    presence: presences.Presence | None = None
    """Only when an event says who joined, and maybe not even then."""
