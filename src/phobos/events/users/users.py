"""What people do besides writing messages."""

import datetime

from phobos import models
from phobos.events import base


class PresenceUpdate(models.Presence, base.Event, frozen=True, kw_only=True):
    """Someone came online, went away or does something else.

    It also comes when only their name or picture changed. It is about
    one server, so it comes several times for someone who shares several
    servers with the bot.

    Games write what they like into `activities`. Phobos leaves out what
    makes no sense. It needs the privileged intent `GUILD_PRESENCES`.
    """


class TypingStart(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone started to write. No event says when they stop.

    It needs the intent `GUILD_MESSAGE_TYPING`, or
    `DIRECT_MESSAGE_TYPING` for direct messages.
    """

    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    user_id: models.Snowflake
    member: models.Member | None = None
    """The same person. None in a direct message."""

    timestamp: int
    """In seconds since 1970."""

    @property
    def started_at(self) -> datetime.datetime:
        """The same moment as a date."""
        return datetime.datetime.fromtimestamp(self.timestamp, datetime.UTC)


class UserUpdate(models.User, base.Event, frozen=True, kw_only=True):
    """The bot's own account changed, such as its name.

    For other people, there is `GuildMemberUpdate`.
    """
