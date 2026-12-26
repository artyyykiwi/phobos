"""Events that a server plans, such as a concert."""

from collections.abc import Mapping
import datetime

import msgspec

from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import members
from phobos.models.guilds import schedule_actions
from phobos.models.users import users


class GuildScheduledEventPrivacyLevel(enums.OpenEnum):
    """Who can see a planned event."""

    GUILD_ONLY = 2
    """Only people in the server."""


class GuildScheduledEventEntityType(enums.OpenEnum):
    """Where a planned event takes place."""

    NONE = 0
    STAGE_INSTANCE = 1
    VOICE = 2
    EXTERNAL = 3
    """Outside the server: on a website, or in the real world."""


class GuildScheduledEventStatus(enums.OpenEnum):
    """How far a planned event is."""

    SCHEDULED = 1
    """It has not started."""

    ACTIVE = 2
    """It is happening now."""

    COMPLETED = 3
    """It is over. This never changes again."""

    CANCELED = 4
    """It will not happen. This never changes again."""


class RecurrenceRuleFrequency(enums.OpenEnum):
    """How often a planned event comes back."""

    YEARLY = 0
    MONTHLY = 1
    WEEKLY = 2
    DAILY = 3


class RecurrenceRuleWeekday(enums.OpenEnum):
    """A day of the week. `date.weekday()` has the same numbers."""

    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5
    SUNDAY = 6


class RecurrenceRuleMonth(enums.OpenEnum):
    """A month."""

    JANUARY = 1
    FEBRUARY = 2
    MARCH = 3
    APRIL = 4
    MAY = 5
    JUNE = 6
    JULY = 7
    AUGUST = 8
    SEPTEMBER = 9
    OCTOBER = 10
    NOVEMBER = 11
    DECEMBER = 12


class RecurrenceRuleWeekdayOfMonth(base.Model, frozen=True, kw_only=True):
    """A day such as the fourth Wednesday of a month."""

    week: int | None = msgspec.field(name="n", default=None)
    """From 1 to 5. Five means the last one."""

    day: RecurrenceRuleWeekday | None = None


class RecurrenceRule(base.Model, frozen=True, kw_only=True):
    """When a planned event comes back.

    A rule has only one of these: `by_weekday`, `by_weekday_of_month`,
    or `by_month` together with `by_month_day`.
    """

    start: datetime.datetime | None = None
    end: datetime.datetime | None = None
    """When it stops. Bots cannot set this."""

    frequency: RecurrenceRuleFrequency | None = None
    interval: int = 1
    """2 means every second time. Only `WEEKLY` allows that."""

    by_weekday: tuple[RecurrenceRuleWeekday, ...] | None = None
    """For `WEEKLY` exactly one day. For `DAILY` one of the groups that
    Discord allows, such as Monday to Friday.
    """

    by_weekday_of_month: tuple[RecurrenceRuleWeekdayOfMonth, ...] | None = (
        msgspec.field(name="by_n_weekday", default=None)
    )
    """For `MONTHLY`, and exactly one."""

    by_month: tuple[RecurrenceRuleMonth, ...] | None = None
    """For `YEARLY`, and exactly one."""

    by_month_day: tuple[int, ...] | None = None
    """For `YEARLY`, and exactly one: the day in the month."""

    by_year_day: tuple[int, ...] | None = None
    """From 1 to 364. Bots cannot set this."""

    count: int | None = None
    """How many times it happens at most. Bots cannot set this."""


class GuildScheduledEventEntityMetadata(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """More about where a planned event takes place."""

    location: str | None = None
    """The place or the link of an `EXTERNAL` event. Up to 100
    characters.
    """


class GuildScheduledEventUserResponse(enums.OpenEnum):
    """What someone answered to a planned event."""

    UNINTERESTED = 0
    INTERESTED = 1


class GuildScheduledEventUser(base.Model, frozen=True, kw_only=True):
    """Someone who wants to hear about a planned event."""

    guild_scheduled_event_id: snowflakes.Snowflake | None = None
    guild_scheduled_event_exception_id: snowflakes.Snowflake | None = None
    """The one date that this is about, if it is not the whole event."""

    user_id: snowflakes.Snowflake | None = None
    user: users.User | None = None
    member: members.Member | None = None
    """Only if you ask for it, and if the person is in the server."""

    response: GuildScheduledEventUserResponse | None = None

    def __post_init__(self) -> None:
        """Tells the member who it is, because Discord does not."""
        if self.member is not None and self.member.user is None:
            member = connected.replace(self.member, user=self.user)
            msgspec.structs.force_setattr(self, "member", member)


class GuildScheduledEventException(base.Model, frozen=True, kw_only=True):
    """One date of a repeated event that differs from the others."""

    event_exception_id: snowflakes.Snowflake | None = None
    """The ID for changing or removing this exception."""

    event_id: snowflakes.Snowflake | None = None
    scheduled_start_time: datetime.datetime | None = None
    """The new start. None if it did not change."""

    scheduled_end_time: datetime.datetime | None = None
    """The new end. None if it did not change."""

    is_canceled: bool = False


class GuildScheduledEventUserCount(base.Model, frozen=True, kw_only=True):
    """How many people want to hear about a planned event."""

    guild_scheduled_event_count: int | None = None
    guild_scheduled_event_exception_counts: Mapping[
        snowflakes.Snowflake, int
    ] = {}
    """The same for single dates, by the ID of the exception."""


class GuildScheduledEvent(
    schedule_actions.GuildScheduledEventActions,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """Something that will happen in a server."""

    guild_id: snowflakes.Snowflake | None = None
    channel_id: snowflakes.Snowflake | None = None
    """None for an `EXTERNAL` event. It has a location instead."""

    creator_id: snowflakes.Snowflake | None = None
    """None if the event was made before 25 October 2021."""

    creator: users.User | None = None
    name: str = ""
    """Up to 100 characters."""

    description: str | None = None
    """Up to 1,000 characters."""

    scheduled_start_time: datetime.datetime | None = None
    scheduled_end_time: datetime.datetime | None = None
    """Only an `EXTERNAL` event always has one."""

    privacy_level: GuildScheduledEventPrivacyLevel | None = None
    status: GuildScheduledEventStatus | None = None
    entity_type: GuildScheduledEventEntityType | None = None
    entity_id: snowflakes.Snowflake | None = None
    """What belongs to the event, such as the talk on a stage."""

    entity_metadata: GuildScheduledEventEntityMetadata | None = None
    """The location of an `EXTERNAL` event."""

    user_count: int | None = None
    """How many people want to hear about it. Only if you ask for it."""

    user_rsvp: GuildScheduledEventUser | None = None
    """What whoever made the request answered."""

    image: str | None = None
    """The name of the picture. `image_url` is the whole address."""

    recurrence_rule: RecurrenceRule | None = None
    """None if it happens only once."""

    guild_scheduled_event_exceptions: tuple[
        GuildScheduledEventException, ...
    ] = ()
    """The dates that do not follow the rule."""

    @property
    def image_url(self) -> str | None:
        """The wide picture above the event."""
        if self.image is None:
            return None
        return images.find_image(f"guild-events/{int(self.id)}", self.image)
