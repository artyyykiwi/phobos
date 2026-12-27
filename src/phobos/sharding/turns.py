"""Decides when a shard may start a new session."""

import asyncio
import collections
from collections.abc import Iterable
import time
from typing import Final

_PAUSE: Final = 5.0  # Discord's own number, in seconds.

_MARGIN: Final = 0.25
"""The seconds that Phobos waits longer than Discord wants.

Discord counts from one message to the next as they arrive. If the
second one was faster on its way, it would come too early.
"""

_TICK: Final = time.get_clock_info("monotonic").resolution
"""How many seconds the clock may be late, or a sleep too short.

On Windows this is 16 ms before Python 3.13.
"""


class Turns:
    """Lets shards start in groups, the lowest numbers first.

    A group has `max_concurrency` shards, which may start at the same
    time. The next group comes when all of them had their turn. Discord
    also wants five seconds between two shards with the same place in
    their groups. Resuming a session needs no turn.
    """

    def __init__(self, numbers: Iterable[int], *, most: int) -> None:
        """Sorts the shards into groups.

        Args:
            numbers: The shards that will start.
            most: Discord's `max_concurrency`.
        """
        self._most = most
        self._groups = collections.defaultdict[int, _Group](_Group)
        for number in sorted(numbers):
            self._groups[number // most].waiting.add(number)
        # Discord counts these shards together: 0, 16 and 32 of 16.
        self._lines = collections.defaultdict[int, _Line](_Line)

    async def wait_for_group(self, number: int) -> None:
        """Waits until all lower groups had their turn.

        Connect only then. Nobody knows how long Discord lets a
        connection wait that never starts a session.
        """
        for index, group in self._groups.items():
            if index < number // self._most:
                await group.is_through.wait()

    async def take(self, number: int) -> None:
        """Waits until this shard may start, also for a second time."""
        await self._lines[number % self._most].take()
        self._groups[number // self._most].leave(number)


class _Group:
    """Shards that may start at the same time."""

    def __init__(self) -> None:
        self.waiting = set[int]()
        """Those that never had a turn."""

        self.is_through = asyncio.Event()

    def leave(self, number: int) -> None:
        """Notes that a shard had its turn."""
        self.waiting.discard(number)
        if not self.waiting:
            self.is_through.set()


class _Line:
    """Shards of which only one may start every five seconds."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()  # First come, first served.
        self._free_at = 0.0

    async def take(self) -> None:
        """Waits for the next turn.

        Who leaves early, because its connection is lost, uses no turn.
        """
        clock = asyncio.get_running_loop()
        async with self._lock:
            await asyncio.sleep(self._free_at - clock.time())
            self._free_at = clock.time() + _PAUSE + _MARGIN + 2 * _TICK
