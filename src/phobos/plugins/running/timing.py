"""Knows the timers of all plugins, and when they may start."""

import asyncio
from collections.abc import Callable

from phobos import errors
from phobos import shared as shared_lib
from phobos import tasks
from phobos.plugins import timers as timers_lib


class Timing:
    """Lets the timers of one manager start, and gives them values.

    A bot loads its plugins before it knows whether it can start at all.
    Until then, no timer may write into a channel.
    """

    def __init__(
        self, values: shared_lib.Values | None, *, is_open: bool
    ) -> None:
        """Starts without timers.

        Args:
            values: What timers can ask for. `None` if there is no
                place for shared values.
            is_open: Whether each timer starts at once.
        """
        self._values = values
        self._is_open = is_open
        self._timers = list[timers_lib.SharedTimer]()
        # Not an `asyncio.Event`, because that belongs to one event
        # loop, and a manager can work in one after the other.
        self._waiting = set[asyncio.Future[None]]()

    def connect(self, timer: tasks.Timer) -> Callable[[], None]:
        """Gives a timer the values that it asks for.

        Returns:
            A function that forgets the timer.

        Raises:
            errors.PluginError: There are none.
        """
        if not isinstance(timer, timers_lib.SharedTimer):
            return lambda: None
        if self._values is None:
            raise errors.PluginError(
                f"The timer {timer.name} asks for shared values, but there "
                "is no place for them. Create the manager with "
                "PluginManager(app, dispatcher=...)."
            )
        timer.values = self._values
        self._timers.append(timer)
        return lambda: self._timers.remove(timer)

    def list_missing(self) -> list[str]:
        """Returns one sentence for each value that nobody shared."""
        return [
            sentence
            for timer in self._timers
            for sentence in timer.list_missing()
        ]

    def open(self) -> None:
        """Starts the timers that wait. New ones start at once."""
        self._is_open = True
        for future in tuple(self._waiting):
            if not future.done():
                future.set_result(None)

    async def run(self, timer: tasks.Timer) -> None:
        """Runs a timer as soon as it may start.

        A cancel stops it, and waits for its last run. A second cancel
        ends that one too.
        """
        if not self._is_open:
            await self._wait()
        timer.start()
        try:
            await timer.wait()
        finally:
            timer.stop()
            try:
                await timer.wait()
            except asyncio.CancelledError:
                timer.abort()
                await timer.wait()
                raise

    async def _wait(self) -> None:
        """Waits until `open` was called."""
        future = asyncio.get_running_loop().create_future()
        self._waiting.add(future)
        try:
            await future
        finally:
            self._waiting.remove(future)
