"""Joins the events of all shards."""

import asyncio

from phobos import events


class Stream:
    """Takes one event at a time, from each shard in turn.

    It keeps no pile of its own. The other events wait inside the client
    of their shard, which has a limit and counts what it drops.
    """

    def __init__(self) -> None:
        """Starts empty."""
        self.error: Exception | None = None
        """Why it ended."""

        self._event: events.Event | None = None
        self._is_free = asyncio.Event()
        self._is_free.set()
        self._changed = asyncio.Event()
        # A lock is fair: who comes first, goes first. So a busy shard
        # cannot push out a quiet one.
        self._line = asyncio.Lock()

    async def put(self, event: events.Event) -> None:
        """Hands over an event, as soon as the last one is taken."""
        async with self._line:
            await self._is_free.wait()
            self._is_free.clear()
            self._event = event
            self._changed.set()

    def end(self, error: Exception) -> None:
        """Raises this error in `get` once the last event is taken."""
        self.error = error
        self._changed.set()

    async def get(self) -> events.Event:
        """Waits for the next event."""
        while self._event is None:
            if self.error is not None:
                raise self.error
            self._changed.clear()
            await self._changed.wait()
        event, self._event = self._event, None
        self._is_free.set()
        return event
