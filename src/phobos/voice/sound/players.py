"""Sends sound at the right moment."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Final, NoReturn

from phobos.voice.sound import packets
from phobos.voice.sound import tracks as tracks_lib

_SILENT_FRAMES: Final = 5
_MOST_LATE: Final = 0.1


class Metronome:
    """Says when the next frame is due. Small delays do not add up."""

    def __init__(self) -> None:
        """Starts with the first `tick`."""
        self._clock = asyncio.get_running_loop()
        self._due = 0.0

    async def tick(self) -> None:
        """Waits until one frame after the last one was due."""
        now = self._clock.time()
        self._due += packets.SECONDS
        if self._due < now - _MOST_LATE:
            # There was a break. Nobody wants to hear it all at once.
            self._due = now + packets.SECONDS
        await asyncio.sleep(self._due - now)


class Player:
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
        self._metronome = Metronome()

    async def run(self) -> NoReturn:
        """Plays until the call is over."""
        while True:
            track = await self._tracks.get()
            await self._play(track)
            track.finish()

    async def _play(self, track: tracks_lib.Track) -> None:
        """Plays one track until it is complete.

        A few silent frames follow each break. Without them, the others
        would hear a click.
        """
        is_speaking = False
        silent_frames = 0
        while True:
            await self._keys.wait()
            frame = track.take()
            if frame is not None:
                silent_frames = _SILENT_FRAMES
            elif silent_frames:
                silent_frames -= 1
                frame = packets.SILENCE
            elif track.is_complete:
                break
            else:
                await track.wait()
                continue
            if not is_speaking:
                await self._speak(True)
                is_speaking = True
            self._send(frame)
            await self._metronome.tick()
        if is_speaking:
            await self._speak(False)
