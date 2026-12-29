"""Sends sound at the right moment."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
import math
import threading
import time
from typing import Final, NoReturn

from phobos.voice.sound import packets
from phobos.voice.sound import tracks as tracks_lib

_log = logging.getLogger(__name__)

_SILENT_FRAMES: Final = 5
_MOST_LATE: Final = 0.1
_QUIET_SECONDS: Final = 60.0


class HoleLog:
    """Explains a hole in the sound, but not again and again."""

    def __init__(self) -> None:
        """Starts as if the last hole was long ago."""
        self._told_at = -math.inf
        self._lock = threading.Lock()  # Each call has its own thread.

    def tell(self, seconds: float, *, now: float) -> None:
        """Writes one warning, at most once a minute.

        Args:
            seconds: How long the hole was.
            now: The time, in seconds.
        """
        with self._lock:
            if now - self._told_at < _QUIET_SECONDS:
                return
            self._told_at = now
        _log.warning(
            "The sound was %.1f seconds late, so the others heard a hole. "
            "Most often, something has blocked your program. Use "
            "`asyncio.sleep` in place of `time.sleep`, `asyncio.to_thread` "
            "for slow functions, and a "
            "`concurrent.futures.ProcessPoolExecutor` for long calculations, "
            "such as `sorted` with a very long list.",
            seconds,
        )


# What blocks a program makes a hole in all of its calls at once, and
# one warning is enough for that.
_holes: Final = HoleLog()


class Metronome:
    """Knows when the next frame is due. Small delays do not add up."""

    def __init__(self, holes: HoleLog) -> None:
        """Nothing is due before `start`.

        Args:
            holes: Learns about every frame that is much too late.
        """
        self._holes = holes
        self._due = 0.0

    def start(self, due: float) -> None:
        """Starts a new beat.

        Args:
            due: The time for the first frame, in seconds.
        """
        self._due = due

    def tick(self, now: float) -> float:
        """Returns how long to wait, after a frame was sent."""
        late = now - self._due
        if late > _MOST_LATE:
            self._holes.tell(late, now=now)
            self._due = now  # Nobody wants to hear it all at once.
        self._due += packets.SECONDS
        return self._due - now


class TrackPlayer:
    """Plays one track after another. It lives in the call's thread."""

    def __init__(
        self,
        tracks: asyncio.Queue[tracks_lib.Track],
        *,
        keys: asyncio.Event,
        send: Callable[[bytes], None],
        speak: Callable[[bool], Awaitable[None]],
    ) -> None:
        """Joins the parts. Nothing plays before `run`.

        Args:
            tracks: What to play.
            keys: Set while there are keys for the encryption.
            send: Sends one frame.
            speak: Tells Discord whether sound follows.
        """
        self._tracks = tracks
        self._keys = keys
        self._send = send
        self._speak = speak
        self._metronome = Metronome(_holes)

    async def run(self) -> NoReturn:
        """Plays until the call is over, or until it moves."""
        while True:
            track = await self._tracks.get()
            try:
                await self._play(track)
            except asyncio.CancelledError:
                # After a move, the next player goes on where this one
                # was. Any other track in the line has ended already.
                self._tracks.put_nowait(track)
                raise
            track.finish()

    async def _play(self, track: tracks_lib.Track) -> None:
        """Plays one track until it is over.

        A few silent frames follow each break. Without them, the others
        would hear a click.
        """
        is_speaking = False
        silent_frames = 0
        while True:
            if not self._keys.is_set():
                await self._keys.wait()
                self._metronome.start(time.monotonic())
            frame = track.take()
            if frame is not None:
                silent_frames = _SILENT_FRAMES
            elif silent_frames:
                silent_frames -= 1
                frame = packets.SILENCE
            elif track.is_over:
                break
            elif track.is_paused and is_speaking:
                # A pause can be long. The next sound says it again, and
                # then its beat starts anew.
                await self._speak(False)
                is_speaking = False
                continue
            else:
                # The source may want a break. But as long as something
                # blocks the user's loop, the next frame is only late.
                blocked = await track.wait()
                self._metronome.start(time.monotonic() - blocked)
                continue
            if not is_speaking:
                await self._speak(True)
                is_speaking = True
                self._metronome.start(time.monotonic())
            self._send(frame)
            await asyncio.sleep(self._metronome.tick(time.monotonic()))
        if is_speaking:
            await self._speak(False)
