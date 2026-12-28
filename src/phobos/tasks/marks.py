"""The decorators that give a function its schedule."""

from collections.abc import Callable, Coroutine
import datetime
import inspect
from typing import Any, Protocol, Unpack

from phobos.tasks import schedules
from phobos.tasks import timers

_MARK = "__phobos_schedules__"

type _MakeTimer = Callable[
    [schedules.Schedule, Callable[..., Coroutine[Any, Any, object]]],
    timers.Timer,
]


class Marker(Protocol):
    """Marks an `async def` that needs nothing, or only `self`.

    In a plugin, it can also ask for shared values. A type checker sees
    no difference between those and other parameters, so a wrong one
    shows up only when the plugin loads.
    """

    def __call__[**P, R](
        self, function: Callable[P, Coroutine[Any, Any, R]], /
    ) -> Callable[P, Coroutine[Any, Any, R]]:
        """Returns the same function."""
        ...


def every(
    interval: datetime.timedelta | None = None,
    **settings: Unpack[schedules.EverySettings],
) -> Marker:
    """Marks a method or a function that runs again and again.

    Nothing runs until a plugin loads it, or until you start what
    `find_timers` returns.

    Example:
        @tasks.every(minutes=10)
        async def save(self) -> None: ...

    Args:
        interval: The time from one start to the next one. Or write it
            in words, such as `minutes=10`.
        **settings: The words, and `now=True` for a first run at once.
            See `EverySettings`.

    Raises:
        ValueError: The interval is impossible, or it is missing.
    """
    return _mark(schedules.Every(interval, **settings))


def daily(time: datetime.time) -> Marker:
    """Marks a method or a function that runs once a day.

    Nothing runs until a plugin loads it, or until you start what
    `find_timers` returns.

    Args:
        time: The time, with a time zone. On Windows, Python knows
            zones such as Europe/Berlin only with the package `tzdata`.

    Raises:
        ValueError: The time has no time zone.
    """
    return _mark(schedules.Daily(time))


def find_timers(
    owner: object, *, make: _MakeTimer = timers.Timer
) -> list[timers.Timer]:
    """Returns a new timer for each mark. None of them runs yet.

    A method that replaces a marked one keeps its marks, unless it has
    its own.

    Args:
        owner: An object with marked methods, or one marked function.
        make: Makes a timer of a schedule and a function, if it should
            not be a `Timer`. A plugin fills in shared values this way.

    Raises:
        ValueError: This is a class, or a method needs an argument.
    """
    if isinstance(owner, type):
        raise ValueError(
            f"{owner.__name__} is a class, but timers need an object. Use "
            f"{owner.__name__}()."
        )
    if inspect.iscoroutinefunction(owner):
        found = getattr(owner, _MARK, ())
        return [make(schedule, owner) for schedule in found]
    marks = {
        name: found
        for kind in reversed(type(owner).__mro__)
        for name, value in vars(kind).items()
        if (found := getattr(value, _MARK, ()))
    }
    return [
        make(schedule, getattr(owner, name))
        for name, found in marks.items()
        for schedule in found
    ]


def _mark(schedule: schedules.Schedule) -> Marker:
    """Returns a decorator that writes the schedule onto a function."""

    def mark(function: Any) -> Any:  # noqa: ANN401 - see `Marker`.
        timers.check_is_async(function)
        # The one that stands next to the function comes first.
        setattr(function, _MARK, (*getattr(function, _MARK, ()), schedule))
        return function

    return mark
