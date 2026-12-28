"""Stops people from using a command too often, or too much at once."""

import collections
from collections.abc import AsyncGenerator, Callable, Hashable
import contextlib
import math
import time

from phobos import callables
from phobos import errors
from phobos import interactions

type Key = Callable[[interactions.Context], Hashable]
"""Says who counts together. Equal answers share one count."""


def by_user(context: interactions.Context) -> Hashable:
    """Counts for each person."""
    return context.user.id


def by_server(context: interactions.Context) -> Hashable:
    """Counts for each server. A direct message counts as one."""
    return context.guild_id or by_channel(context)


def by_channel(context: interactions.Context) -> Hashable:
    """Counts for each channel."""
    return context.channel_id or by_user(context)


def everyone(_context: interactions.Context) -> Hashable:
    """Counts all people together."""
    return None


class Cooldown:
    """A check that lets people wait after some uses.

    Two commands with the same object count together. Put it after all
    other checks, so a refused person does not use up a try.
    """

    def __init__(
        self, uses: int, *, seconds: float, by: Key = by_user
    ) -> None:
        """Starts with nobody waiting.

        Args:
            uses: How many uses to allow.
            seconds: How long each use counts.
            by: Who counts together, such as `hooks.by_server`.

        Raises:
            ValueError: This would never allow a use, or never end.
            errors.CommandError: `by` could not count anybody.
        """
        if uses < 1 or seconds <= 0:
            raise ValueError("A cooldown needs 1 use or more, and some time.")
        _check_key(type(self).__name__, by)
        self._uses = uses
        self._seconds = seconds
        self._by = by
        # Who used it last stands at the end. So old ones are in front.
        self._used: dict[Hashable, collections.deque[float]] = {}

    async def __call__(self, context: interactions.Context) -> None:
        """Counts one use, or refuses it."""
        now = time.monotonic()
        self._forget(now)
        key = self._by(context)
        times = self._used.get(key) or collections.deque(maxlen=self._uses)
        if len(times) == self._uses:
            left = times[0] + self._seconds - now
            if left > 0:
                seconds = math.ceil(left)
                unit = "second" if seconds == 1 else "seconds"
                raise errors.CheckFailedError(
                    f"Try again in {seconds} {unit}."
                )
        times.append(now)
        self._used.pop(key, None)
        self._used[key] = times

    def _forget(self, now: float) -> None:
        """Drops everybody whose uses do not count any more."""
        while self._used:
            key = next(iter(self._used))
            if self._used[key][-1] + self._seconds > now:
                return
            del self._used[key]


class Limit:
    """A hook that allows some runs at the same time.

    Two commands with the same object count together.
    """

    def __init__(self, count: int, *, by: Key = by_user) -> None:
        """Starts with nothing running.

        Args:
            count: How many runs to allow.
            by: Who counts together, such as `hooks.by_server`.

        Raises:
            ValueError: This would never allow a run.
            errors.CommandError: `by` could not count anybody.
        """
        if count < 1:
            raise ValueError("A limit must allow 1 run or more.")
        _check_key(type(self).__name__, by)
        self._count = count
        self._by = by
        self._running = collections.Counter[Hashable]()

    @contextlib.asynccontextmanager
    async def __call__(
        self, context: interactions.Context
    ) -> AsyncGenerator[None]:
        """Keeps a place while the command runs."""
        key = self._by(context)
        if self._running[key] >= self._count:
            raise errors.CheckFailedError(
                "This is still running. Please wait."
            )
        self._running[key] += 1
        try:
            yield
        finally:
            self._running[key] -= 1
            if not self._running[key]:
                del self._running[key]


def _check_key(owner: str, by: Key) -> None:
    """Refuses a function that would count everybody alone, or fail.

    Raises:
        errors.CommandError: It is written the wrong way.
    """
    if problem := callables.find_plain_problem(by, "context"):
        name = callables.get_name(by)
        raise errors.CommandError(
            f"{owner}: {repr(name) if callable(by) else name} cannot be by, "
            f"because {problem}"
        )
