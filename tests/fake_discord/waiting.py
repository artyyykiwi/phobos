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
