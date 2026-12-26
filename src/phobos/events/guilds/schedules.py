"""Events in the sense of parties: what a server plans."""

from phobos import models
from phobos.events import base


class ScheduledEventEvent(base.Event):
    """Something happened to one planned event of a server.

    These events need the intent `GUILD_SCHEDULED_EVENTS`.
    """

    __slots__ = ()

    id: models.Snowflake
    guild_id: models.Snowflake | None
    name: str


class GuildScheduledEventCreate(
    models.GuildScheduledEvent, ScheduledEventEvent, frozen=True, kw_only=True
):
    """A server plans something new."""


class GuildScheduledEventUpdate(
    models.GuildScheduledEvent, ScheduledEventEvent, frozen=True, kw_only=True
):
    """A plan changed, or it began or ended, as `status` says."""


class GuildScheduledEventDelete(
    models.GuildScheduledEvent, ScheduledEventEvent, frozen=True, kw_only=True
):
    """A plan is gone. This is how it looked."""


class GuildScheduledEventUserAdd(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Someone is interested in a planned event.

    It needs the intent `GUILD_SCHEDULED_EVENTS`.
    """

    guild_scheduled_event_id: models.Snowflake
    user_id: models.Snowflake
    guild_id: models.Snowflake


class GuildScheduledEventUserRemove(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Someone is no longer interested in a planned event.

    It needs the intent `GUILD_SCHEDULED_EVENTS`.
    """

    guild_scheduled_event_id: models.Snowflake
    user_id: models.Snowflake
    guild_id: models.Snowflake
