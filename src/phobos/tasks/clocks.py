"""Where timers read the time. A test can give them another clock."""

import asyncio
import datetime
import time
from typing import override


class Clock:
    """The clock of this computer. Someone may set it at any moment."""

    def now(self) -> datetime.datetime:
        """Returns the time, in UTC."""
        return datetime.datetime.now(datetime.UTC)

    async def sleep(self, seconds: float) -> None:
        """Waits. Other tasks always get a chance to run."""
        await asyncio.sleep(seconds)


class SteadyClock(Clock):
    """A clock that nobody can set. It only ever moves on."""

    def __init__(self) -> None:
        """Starts with the time of this computer."""
        self._start = super().now()
        self._zero = time.monotonic()

    @override
    def now(self) -> datetime.datetime:
        passed = time.monotonic() - self._zero
        return self._start + datetime.timedelta(seconds=passed)
