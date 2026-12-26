"""The timers of a bot itself, outside its plugins."""

import asyncio
from collections.abc import Callable
import logging
from typing import Final, Self

from phobos import tasks

_log = logging.getLogger(__name__)

_PATIENCE: Final = 5.0
"""The seconds that all timers together get to clean up."""


class Timers:
    """Starts and stops all timers together."""

    def __init__(self) -> None:
        """Starts without timers."""
        self._timers: list[tasks.Timer] = []
        self._is_open = False

    def add(self, timer: tasks.Timer) -> Callable[[], None]:
        """Adds a timer. If the others run, it starts at once.

        Returns:
            A function that stops it and takes it away.
        """
        self._timers.append(timer)
        if self._is_open:
            timer.start()

        def remove() -> None:
            if timer in self._timers:
                self._timers.remove(timer)
                timer.stop()

        return remove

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
        deadline = asyncio.get_running_loop().time() + _PATIENCE
        for timer in self._timers:
            try:
                async with asyncio.timeout_at(deadline):
                    await timer.wait()
            except TimeoutError:
                _log.error(
                    "The timer %s was stopped, but it still runs", timer.name
                )
