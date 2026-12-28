"""What waits between the user's code and the connection.

Both queues live as long as the client, so they survive a reconnect.
"""

import asyncio
import collections
import contextlib
import logging
from typing import Final

from phobos import events
from phobos.gateway import frames
from phobos.gateway import limits

_log = logging.getLogger(__name__)

_MOST_CHANGES: Final = 5
_CHANGE_SECONDS: Final = 21.0
"""Discord allows 5 changes of the presence in 20 seconds. The last
second is for a message that takes longer on its way than the next one.
"""

_SPARE: Final = 20
"""How many of the messages in a minute no question may use."""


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
    """Frames that wait until Discord accepts the client.

    There are three lines, because Discord allows few messages in a
    minute. A new presence goes first, because only five come in a
    while. A person waits for a voice call, so that one is next. A
    thousand questions for members go last, and leave some room.
    """

    def __init__(self) -> None:
        """Starts empty."""
        self._voice = collections.deque[bytes]()
        self._presence: bytes | None = None
        self._questions = collections.deque[bytes]()
        # Changes count for the bot, and not for one connection.
        self._changes = limits.SendLimiter(
            most=_MOST_CHANGES, seconds=_CHANGE_SECONDS
        )
        self._error: Exception | None = None
        self._changed = asyncio.Event()

    @property
    def has_voice(self) -> bool:
        """Whether a voice state still waits to go out."""
        return bool(self._voice)

    def put(self, raw: bytes, *, opcode: int) -> None:
        """Adds a frame at the end of its line.

        Args:
            raw: The frame.
            opcode: What it is. Only the newest presence counts, so it
                takes the place of one that still waits.
        """
        if self._error is not None:
            raise self._error
        if opcode == frames.Opcode.UPDATE_PRESENCE:
            self._presence = raw
        elif opcode == frames.Opcode.UPDATE_VOICE_STATE:
            self._voice.append(raw)
        else:
            self._questions.append(raw)
        self._changed.set()

    def end(self, error: Exception) -> None:
        """Raises this error in `put` from now on."""
        self._error = error

    async def next(self, limiter: limits.SendLimiter) -> bytes:
        """Waits for the frame that goes out now, and leaves it there.

        Call `remove` after it went out. If the connection is lost
        before that, the next connection sends it.

        Args:
            limiter: What the connection may still send.
        """
        clock = asyncio.get_running_loop()
        while True:
            self._changed.clear()
            now = clock.time()
            waits = self._find_waits(now, limiter)
            for raw, seconds in waits:
                if not seconds:
                    if raw is self._presence:
                        self._changes.count(now)
                    return raw
            # Something more urgent may come, or a newer presence.
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(
                    min((seconds for _, seconds in waits), default=None)
                ):
                    await self._changed.wait()

    def _find_waits(
        self, now: float, limiter: limits.SendLimiter
    ) -> list[tuple[bytes, float]]:
        """Returns the first of each line, and how long it waits."""
        waits = list[tuple[bytes, float]]()
        if self._presence is not None:
            wait = max(limiter.wait(now), self._changes.wait(now))
            waits.append((self._presence, wait))
        if self._voice:
            waits.append((self._voice[0], limiter.wait(now)))
        if self._questions:
            wait = limiter.wait(now, spare=_SPARE)
            waits.append((self._questions[0], wait))
        return waits

    def remove(self, raw: bytes) -> None:
        """Forgets a frame that went out.

        While it did, a newer presence may have come. That one stays.
        """
        if raw is self._presence:
            self._presence = None
        for line in (self._voice, self._questions):
            if line and line[0] is raw:
                line.popleft()
