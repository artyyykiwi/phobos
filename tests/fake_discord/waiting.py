"""Waiting for something to happen."""

import asyncio
from collections.abc import Callable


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
