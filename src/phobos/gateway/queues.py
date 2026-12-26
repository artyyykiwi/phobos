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

    def __init__(self, most: int, *, label: str = "") -> None:
        """Starts empty.

        Args:
            most: How many events it holds.
            label: What its lines in the log start with.
        """
        self.dropped = 0
        self._label = label
        self._events = collections.deque[events.Event](maxlen=most)
        self._error: Exception | None = None
        self._changed = asyncio.Event()

    def put(self, event: events.Event) -> None:
        """Adds an event and never waits. The oldest one makes room."""
        if len(self._events) == self._events.maxlen:
            if not self.dropped:
                _log.warning(
                    "%sThe loop is too slow. %d events wait, and the oldest "
                    "ones are dropped now. `dropped` counts them",
                    self._label,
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
        self._frames = dict[object, bytes]()
        self._error: Exception | None = None
        self._filled = asyncio.Event()

    def put(self, raw: bytes, *, topic: int | None = None) -> None:
        """Adds a frame at the end.

        Args:
            raw: The frame.
            topic: The frame takes the place of a waiting one with the
                same topic, which is an opcode. Without a topic, every
                frame counts.
        """
        if self._error is not None:
            raise self._error
        self._frames[object() if topic is None else topic] = raw
        self._filled.set()

    def end(self, error: Exception) -> None:
        """Raises this error in `put` from now on."""
        self._error = error

    async def first(self) -> bytes:
        """Waits for the oldest frame and leaves it in its place.

        Call `remove` after it went out. If the connection is lost
        before that, the next connection sends it.
        """
        while not self._frames:
            self._filled.clear()
            await self._filled.wait()
        return next(iter(self._frames.values()))

    def remove(self, raw: bytes) -> None:
        """Forgets a frame that went out.

        While it did, a newer one with the same topic may have come.
        That one stays.
        """
        key, first = next(iter(self._frames.items()))
        if first is raw:
            del self._frames[key]
