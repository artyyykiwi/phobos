"""When a timer runs. Nothing here waits, so it is easy to test."""

import abc
from collections.abc import Mapping
import datetime
from typing import Final, TypedDict, override

from phobos.tasks import clocks

_DAY: Final = datetime.timedelta(days=1)
_LONGEST: Final = datetime.timedelta(days=36_525)


class Schedule(abc.ABC):
    """Says when a timer runs next. Extend it for a rule of your own."""

    starts_at_once: bool = False
    """Whether the first run comes when the timer starts."""

    def __init__(self, clock: clocks.Clock) -> None:
        """Chooses the clock that this schedule follows."""
        self.clock = clock

    @abc.abstractmethod
    def next_after(
        self, now: datetime.datetime, *, last: datetime.datetime
    ) -> datetime.datetime:
        """Returns the first moment that is later than `now`, in UTC.

        Args:
            now: What the clock shows.
            last: The moment that the last run was meant for. Before the
                first run, this is when the timer started.
        """


class EverySettings(TypedDict, total=False):
    """How `every` can be written without a `datetime.timedelta`.

    The numbers are added up, so `hours=1, minutes=30` is 90 minutes.
    """

    seconds: float
    """The seconds from one start to the next one."""

    minutes: float
    """The minutes."""

    hours: float
    """The hours."""

    days: float
    """The days. Each has 24 hours, also when the clocks change."""

    now: bool
    """Whether the first run comes at once, not after one interval."""


class Every(Schedule):
    """Runs again and again, with the same time in between."""

    def __init__(
        self,
        interval: datetime.timedelta | None = None,
        *,
        seconds: float = 0,
        minutes: float = 0,
        hours: float = 0,
        days: float = 0,
        now: bool = False,
        clock: clocks.Clock | None = None,
    ) -> None:
        """Sets the interval, as an object or in words.

        Args:
            interval: The time from one start to the next one.
            seconds: The interval in seconds. All words are added up.
            minutes: The same in minutes.
            hours: The same in hours.
            days: The same in days of 24 hours. For a time of the day,
                there is `Daily`.
            now: Whether the first run comes when the timer starts.
                Without this, it comes after one interval.
            clock: What to use instead of a `SteadyClock`.

        Raises:
            ValueError: The interval is impossible, or it is missing.
        """
        words = {
            "seconds": seconds,
            "minutes": minutes,
            "hours": hours,
            "days": days,
        }
        interval = _find_interval(interval, words)
        if not datetime.timedelta() < interval <= _LONGEST:
            raise ValueError(
                "The interval must be longer than zero and at most 100 "
                f"years, but it is {interval}."
            )
        super().__init__(clock or clocks.SteadyClock())
        self.interval = interval
        self.starts_at_once: bool = now

    @override
    def next_after(
        self, now: datetime.datetime, *, last: datetime.datetime
    ) -> datetime.datetime:
        # Whole steps from the last moment, not from now. So it does not
        # drift, and steps that a long run has missed are left out.
        steps = max(0, (now - last) // self.interval) + 1
        return last + steps * self.interval


class Daily(Schedule):
    """Runs once a day, when the clocks of one place show a time."""

    def __init__(
        self, time: datetime.time, *, clock: clocks.Clock | None = None
    ) -> None:
        """Sets the time.

        On the day when an hour is left out, a time in that hour comes
        one hour later. When an hour comes twice, the first one counts.

        Args:
            time: The time, with a time zone.
            clock: What to use instead of the clock of this computer.

        Raises:
            ValueError: The time has no time zone.
        """
        if not _is_a(datetime.time, time):
            raise ValueError(
                "The time must be a datetime.time, such as datetime.time(9, "
                f"tzinfo=datetime.UTC), but it is {time!r}."
            )
        if time.tzinfo is None:
            raise ValueError(
                f"{time} has no time zone, so the timer would move when the "
                "bot moves to another computer. Add one, such as "
                'tzinfo=zoneinfo.ZoneInfo("Europe/Berlin").'
            )
        super().__init__(clock or clocks.Clock())
        # The first of a double hour.
        self.time: datetime.time = time.replace(fold=0)

    @override
    def next_after(
        self, now: datetime.datetime, *, last: datetime.datetime
    ) -> datetime.datetime:
        if now < last < now + _DAY:
            # Someone set the clock back a little. Do not run again.
            now = last
        today = now.astimezone(self.time.tzinfo).date()
        # If the clocks jump over midnight, yesterday's time comes
        # today. If they go back over it, tomorrow's may be gone.
        moments = (
            datetime.datetime.combine(
                today + days * _DAY, self.time
            ).astimezone(datetime.UTC)
            for days in range(-1, 3)
        )
        return next(moment for moment in moments if moment > now)


def _find_interval(
    interval: datetime.timedelta | None, words: Mapping[str, float]
) -> datetime.timedelta:
    """Joins the two ways to write an interval.

    Raises:
        ValueError: There is none, or both, or something is no number.
    """
    given = {name: number for name, number in words.items() if number != 0}
    if interval is not None:
        if not _is_a(datetime.timedelta, interval):
            raise ValueError(
                "The interval must be a datetime.timedelta, such as "
                f"datetime.timedelta(minutes=5), but it is {interval!r}. Or "
                "write it in words, such as minutes=5."
            )
        if given:
            raise ValueError(
                f"Write the interval in one way: {interval!r} or "
                f"{', '.join(given)}, not both."
            )
        return interval
    if not given:
        raise ValueError(
            "The interval must be longer than zero. Write how often this "
            "runs, such as minutes=5."
        )
    try:
        return datetime.timedelta(**given)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(
            "The interval must be made of numbers that Python can add up, "
            f"but it is {given}."
        ) from error


def _is_a(kind: type, value: object) -> bool:
    """Whether the type is right. Type checkers can miss a mistake."""
    return isinstance(value, kind)
