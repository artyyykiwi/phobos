"""When a timer runs. Nothing here waits, so it is easy to test."""

import abc
import datetime
from typing import Final, override

from phobos.tasks import clocks

_DAY: Final = datetime.timedelta(days=1)
_LONGEST: Final = datetime.timedelta(days=36_525)


class Schedule(abc.ABC):
    """Says when a timer runs next. Extend it for a rule of your own."""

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


class Every(Schedule):
    """Runs again and again, with the same time in between."""

    def __init__(
        self,
        interval: datetime.timedelta,
        *,
        clock: clocks.Clock | None = None,
    ) -> None:
        """Sets the interval.

        Args:
            interval: The time from one start to the next one. The first
                run comes after one interval.
            clock: What to use instead of a `SteadyClock`.

        Raises:
            ValueError: The interval is impossible.
        """
        if not _is_a(datetime.timedelta, interval):
            raise ValueError(
                "The interval must be a datetime.timedelta, such as "
                f"datetime.timedelta(minutes=5), but it is {interval!r}."
            )
        if not datetime.timedelta() < interval <= _LONGEST:
            raise ValueError(
                "The interval must be longer than zero and at most 100 "
                f"years, but it is {interval}."
            )
        super().__init__(clock or clocks.SteadyClock())
        self.interval = interval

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


def _is_a(kind: type, value: object) -> bool:
    """Whether the type is right. Type checkers can miss a mistake."""
    return isinstance(value, kind)
