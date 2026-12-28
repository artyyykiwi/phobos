"""The timers of a bot itself, outside its plugins."""

import asyncio
from collections.abc import Callable
import logging
from typing import Final, Self
import weakref

from phobos import plugins
from phobos import shared as shared_lib
from phobos import tasks

_log = logging.getLogger(__name__)

_PATIENCE: Final = 5.0
"""The seconds that all timers together get to clean up."""


class Timers:
    """Starts and stops all timers together."""

    def __init__(self, values: shared_lib.Values) -> None:
        """Starts without timers.

        Args:
            values: What timers can ask for.
        """
        self._values = values
        self._timers: list[tasks.Timer] = []
        # Those that somebody took away. The last run of one can still
        # clean up, and that keeps the timer alive. After it, this
        # forgets the timer by itself.
        self._stopped = weakref.WeakSet[tasks.Timer]()
        self._is_open = False

    def add(self, timer: tasks.Timer) -> Callable[[], None]:
        """Adds a timer. If the others run, it starts at once.

        Returns:
            A function that stops it and takes it away.
        """
        if isinstance(timer, plugins.SharedTimer):
            timer.values = self._values
        self._timers.append(timer)
        if self._is_open:
            timer.start()

        def remove() -> None:
            if timer in self._timers:
                self._timers.remove(timer)
                self._stopped.add(timer)
                timer.stop()

        return remove

    def list_missing(self) -> list[str]:
        """Returns one sentence for each value that nobody shared."""
        return [
            sentence
            for timer in self._timers
            if isinstance(timer, plugins.SharedTimer)
            for sentence in timer.list_missing()
        ]

    async def __aenter__(self) -> Self:
        """Starts all of them."""
        self._is_open = True
        for timer in self._timers:
            timer.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Stops all of them, and waits until they have cleaned up."""
        self._is_open = False
        for timer in self._timers:
            timer.stop()
        # A copy, because a run may take its own timer away while this
        # waits. One that somebody has started again is not ours.
        timers = {
            *self._timers,
            *(timer for timer in self._stopped if not timer.is_running),
        }
        deadline = asyncio.get_running_loop().time() + _PATIENCE
        for timer in timers:
            try:
                async with asyncio.timeout_at(deadline):
                    await timer.wait()
            except TimeoutError:
                _log.error(
                    "The timer %s was stopped, but it still runs", timer.name
                )
