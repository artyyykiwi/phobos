"""Waiting for something to happen, and the time until then."""

import asyncio
from collections.abc import Callable
import time

TICK = time.get_clock_info("monotonic").resolution
"""How many seconds a wait may be too short, or a time too early.

Windows moves the clock of the event loop only every 16 ms before Python
3.13. Everywhere else this is next to nothing.
"""

_START = time.time() - time.perf_counter()


def read_exact_time() -> float:
    """Returns the time as Discord knows it, on every system."""
    return _START + time.perf_counter()


def make_id(*, days: float) -> int:
    """Returns the ID that Discord gave to something so many days ago."""
    since_2015 = read_exact_time() - 1_420_070_400 - days * 86_400
    return int(since_2015 * 1000) << 22


async def until(
    condition: Callable[[], object], *, seconds: float = 5.0
) -> None:
    """Waits until the condition is true.

    Raises:
        TimeoutError: It did not become true in time.
    """
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.001)


class JumpingLoop(asyncio.SelectorEventLoop):
    """Moves its clock instead of waiting, so five seconds take none."""

    def __init__(self) -> None:
        super().__init__()
        self._now = 1_000.0
        self._real_select = self._selector.select
        self._selector.select = self._jump

    def _jump(self, timeout: float | None):
        assert timeout is not None, "Everyone waits, and nothing will come."
        self._now += timeout
        return self._real_select(0)

    def time(self) -> float:
        return self._now
