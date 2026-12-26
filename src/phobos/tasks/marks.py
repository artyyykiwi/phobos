"""The decorators that give a function its schedule."""

from collections.abc import Callable, Coroutine
import datetime
import inspect
from typing import Any, Protocol, overload

from phobos.tasks import schedules
from phobos.tasks import timers

_MARK = "__phobos_schedules__"


class Marker(Protocol):
    """Marks an `async def` that needs nothing, or only `self`."""

    @overload
    def __call__[R](
        self, function: Callable[[], Coroutine[Any, Any, R]], /
    ) -> Callable[[], Coroutine[Any, Any, R]]: ...
    @overload
    def __call__[S, R](
        self, method: Callable[[S], Coroutine[Any, Any, R]], /
    ) -> Callable[[S], Coroutine[Any, Any, R]]: ...
    def __call__(self, function: Any, /) -> Any:
        """Returns the same function."""
        ...


def every(interval: datetime.timedelta) -> Marker:
    """Marks a method or a function that runs again and again.

    Nothing runs until a plugin loads it, or until you start what
    `find_timers` returns.

    Args:
        interval: The time from one start to the next one. The first run
            comes after one interval.

    Raises:
        ValueError: The interval is impossible.
    """
    return _mark(schedules.Every(interval))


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


def find_timers(owner: object) -> list[timers.Timer]:
    """Returns a new timer for each mark. None of them runs yet.

    A method that replaces a marked one keeps its marks, unless it has
    its own.

    Args:
        owner: An object with marked methods, or one marked function.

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
        return [timers.Timer(schedule, owner) for schedule in found]
    marks = {
        name: found
        for kind in reversed(type(owner).__mro__)
        for name, value in vars(kind).items()
        if (found := getattr(value, _MARK, ()))
    }
    return [
        timers.Timer(schedule, getattr(owner, name))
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
