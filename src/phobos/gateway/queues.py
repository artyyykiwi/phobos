"""What waits between the user's code and the connection.

Both queues live as long as the client, so they survive a reconnect.
"""

import asyncio
import collections
import logging

from phobos import events

_log = logging.getLogger(__name__)


class Inbox:
    """Events that wait for the user's loop."""

    def __init__(self, most: int) -> None:
        """Holds at most this many events."""
        self.dropped = 0
        self._events = collections.deque[events.Event](maxlen=most)
        self._error: Exception | None = None
        self._changed = asyncio.Event()

    def put(self, event: events.Event) -> None:
        """Adds an event and never waits. The oldest one makes room."""
        if len(self._events) == self._events.maxlen:
            if not self.dropped:
                _log.warning(
                    "The loop is too slow. %d events wait, and the oldest "
                    "ones are dropped now. `dropped` counts them",
                    len(self._events),
                )
            self.dropped += 1
        self._events.append(event)
        self._changed.set()

    def end(self, error: Exception) -> None:
        """Raises this error in `get` once all events are taken."""
        self._error = error
        self._changed.set()

    async def get(self) -> events.Event:
        """Waits for the next event."""
        # While events are in line, nothing below waits. Then a loop
        # body that never waits either would stop the heartbeats.
        await asyncio.sleep(0)
        while not self._events:
            if self._error is not None:
                raise self._error
            self._changed.clear()
            await self._changed.wait()
        return self._events.popleft()


class Outbox:
    """Frames that wait until Discord accepts the client, in order."""

    def __init__(self) -> None:
        """Starts empty."""
        self._frames = collections.deque[bytes]()
        self._error: Exception | None = None
        self._filled = asyncio.Event()

    def put(self, raw: bytes) -> None:
        """Adds a frame at the end."""
        if self._error is not None:
            raise self._error
        self._frames.append(raw)
        self._filled.set()

    def end(self, error: Exception) -> None:
        """Raises this error in `put` from now on."""
        self._error = error

    async def first(self) -> bytes:
        """Waits for the oldest frame and leaves it in its place.

        Call `remove_first` after it went out. If the connection is lost
        before that, the next connection sends it.
        """
        while not self._frames:
            self._filled.clear()
            await self._filled.wait()
        return self._frames[0]

    def remove_first(self) -> None:
        """Forgets the oldest frame."""
        self._frames.popleft()
