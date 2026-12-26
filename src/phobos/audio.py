"""Turns sound files into Opus.

This part knows nothing about Discord, so any program can use it.
"""

import asyncio
from collections.abc import AsyncGenerator, Generator, Iterable
import itertools
import logging
import os
import threading
from typing import Final

try:
    import av
    from av import container as containers
except ImportError as error:
    raise ImportError(
        "phobos.audio needs the package av. Install Phobos with its extra "
        "`audio`."
    ) from error

_log = logging.getLogger(__name__)

_RATE: Final = 48_000
_FRAMES_AT_ONCE: Final = 50


async def open_file(path: str | os.PathLike[str]) -> AsyncGenerator[bytes]:
    """Yields the sound of a file, as Opus frames of 20 ms.

    They have two channels and 48,000 samples a second. The file can
    have any format that FFmpeg knows, and a video works too. Damaged
    parts are skipped, with a warning in the log. Threads do the work,
    so the event loop stays free.

    The file closes at the end of the sound, or when this generator
    closes. After a `break`, call `aclose`, or use `contextlib.aclosing`
    around the loop.

    Args:
        path: The file. It must be on this computer.

    Yields:
        One frame after another.

    Raises:
        OSError: There is no such file, or it cannot be opened.
        ValueError: Nothing in the file can be played.
    """
    file = _File(os.fspath(path))
    try:
        while frames := await asyncio.to_thread(file.read):
            for frame in frames:
                yield frame
    finally:
        # A cancel must not stop this, or the file could stay open.
        await asyncio.shield(asyncio.to_thread(file.close))


class _File:
    """The frames of one file. Threads take turns to use it."""

    def __init__(self, name: str) -> None:
        """Opens nothing yet, because that can take long."""
        self._frames = _encode(name)
        self._lock = threading.Lock()

    def read(self) -> list[bytes]:
        """Returns the next frames, or none at the end."""
        with self._lock:
            return list(itertools.islice(self._frames, _FRAMES_AT_ONCE))

    def close(self) -> None:
        """Closes the file as soon as no other thread reads it."""
        with self._lock:
            self._frames.close()


def _encode(name: str) -> Generator[bytes]:
    """Turns the sound of a file into Opus, bit by bit."""
    encoder = av.AudioCodecContext.create("libopus", "w")
    encoder.format = "s16"
    encoder.layout = "stereo"
    encoder.sample_rate = _RATE
    with _open(name) as container:
        for sound in _convert(_decode(name, container)):
            yield from map(bytes, encoder.encode(sound))
        # This asks for what is still inside.
        yield from map(bytes, encoder.encode(None))


def _open(name: str) -> containers.InputContainer:
    """Opens a file. FFmpeg finds out by itself what is in it."""
    try:
        # Without `file:`, FFmpeg takes `Artist: Title.mp3` for an
        # address, and a real address would open a connection.
        return av.open(f"file:{name}")
    except EOFError as error:
        raise ValueError(f"{name} ends too early.") from error


def _decode(
    name: str, container: containers.InputContainer
) -> Generator[av.AudioFrame]:
    """Yields the sound. Like every player, it skips what is broken."""
    if not container.streams.audio:
        raise ValueError(f"{name} has no sound in it.")
    stream = container.streams.audio[0]
    packets = container.demux(stream)
    has_sound = False
    problem: Exception | None = None
    while True:
        try:
            packet = next(packets, None)
            if packet is None:
                break
            sounds = stream.decode(packet)
        except Exception as error:  # Broken data can raise anything.
            if problem is None:
                problem = error
                _log.warning("%s is damaged. Skipped a part. %s", name, error)
            continue
        has_sound = has_sound or bool(sounds)
        yield from sounds
    if not has_sound:
        raise ValueError(f"{name} has no readable sound.") from problem


def _convert(sounds: Iterable[av.AudioFrame]) -> Generator[av.AudioFrame]:
    """Gives all sound the same form.

    In files that were joined into one, the form can change.
    """
    for _, alike in itertools.groupby(sounds, _describe):
        resampler = av.AudioResampler("s16", "stereo", _RATE)
        # `None` at the end asks for what is still inside.
        for sound in itertools.chain(alike, [None]):
            yield from resampler.resample(sound)


def _describe(sound: av.AudioFrame) -> tuple[str, str, int]:
    """Returns what a resampler wants to be always the same."""
    return sound.format.name, sound.layout.name, sound.sample_rate
