"""How the sound of one `play` gets from the user's loop to the call."""

import asyncio
import collections
from collections.abc import AsyncGenerator, AsyncIterable
import time
from typing import Final

from phobos.voice import threads

_FRAMES_AHEAD: Final = 50  # One second, in case the user's loop is busy.


class Track:
    """A line of frames between two threads.

    The user's loop puts them in with `play`, a second ahead. The call's
    thread takes them out, and everything below `take` belongs to it.
    """

    def __init__(self, *, user: threads.Loop, voice: threads.Loop) -> None:
        """Starts empty.

        Args:
            user: The loop that has the frames.
            voice: The loop that sends them.
        """
        self._user = user
        self._voice = voice

        # These belong to the user's loop.
        self._room = asyncio.Semaphore(_FRAMES_AHEAD)
        self._end = asyncio.get_running_loop().create_future()

        # These belong to the call's thread.
        self.is_complete = False
        self._frames = collections.deque[bytes]()
        self._changed = asyncio.Event()

    async def play(self, source: AsyncIterable[bytes]) -> None:
        """Puts all frames in, and waits until they are sent.

        Raises:
            Exception: The source failed, or the call is over.
        """
        feeder = asyncio.create_task(self._feed(source))
        try:
            await asyncio.wait(
                [feeder, self._end], return_when=asyncio.FIRST_COMPLETED
            )
            if feeder.done():
                feeder.result()  # This raises what the source raised.
            error = await self._end
            if error is not None:
                raise error
        finally:
            self._voice.call(self._stop)
            feeder.cancel()
            await asyncio.wait([feeder])
            if not feeder.cancelled():
                feeder.exception()  # Python would complain about it.

    def end(self, error: Exception | None = None) -> None:
        """Makes `play` return, or raise this error."""
        if not self._end.done():
            self._end.set_result(error)

    async def _feed(self, source: AsyncIterable[bytes]) -> None:
        """Takes frames from the user, as fast as there is room."""
        frames = aiter(source)
        try:
            async for frame in frames:
                await self._room.acquire()
                self._voice.call(self._add, bytes(frame))
            self._voice.call(self._complete)
        finally:
            # Leaving the loop does not close a generator, and it may
            # hold an open file.
            if isinstance(frames, AsyncGenerator):
                await frames.aclose()

    def take(self) -> bytes | None:
        """Returns the next frame, or `None` if there is none now."""
        if not self._frames:
            return None
        self._user.call(self._room.release)
        return self._frames.popleft()

    async def wait(self) -> float:
        """Waits for another frame, or for the end of the track.

        Returns:
            How many seconds the user's loop was blocked at first. A
            free loop answers almost at once.
        """
        self._changed.clear()
        answer = asyncio.Event()
        asked_at = time.monotonic()
        self._user.call(self._voice.call, answer.set)
        await answer.wait()
        blocked = time.monotonic() - asked_at
        await self._changed.wait()
        return blocked

    def finish(self) -> None:
        """Says that everything was sent."""
        self._user.call(self.end)

    def _add(self, frame: bytes) -> None:
        """Puts a frame at the end."""
        self._frames.append(frame)
        self._changed.set()

    def _complete(self) -> None:
        """Notes that no more frames come."""
        self.is_complete = True
        self._changed.set()

    def _stop(self) -> None:
        """Throws away what was not sent yet."""
        self._frames.clear()
        self._complete()
