"""Turns sound files into Opus.

This part knows nothing about Discord, so any program can use it.
"""

import asyncio
from collections.abc import (
    AsyncGenerator,
    Buffer,
    Callable,
    Generator,
    Iterable,
)
import contextlib
import errno
import inspect
import io
import itertools
import logging
import os
import threading
from typing import Any, Final, Protocol, override

try:
    import av
    from av import container as containers
    from av import filter as filters
except ImportError as error:
    raise ImportError(
        "phobos.audio needs the package av. Install Phobos with its extra "
        "`audio`."
    ) from error

_log = logging.getLogger(__name__)

_RATE: Final = 48_000
_FRAMES_AT_ONCE: Final = 10  # A new volume counts after these.

# What Opus itself can do (RFC 6716).
_LOWEST_BITRATE: Final = 6_000
_HIGHEST_BITRATE: Final = 510_000

_LOUDEST: Final = 2.0

# When FFmpeg makes two channels out of one, each of them gets half of
# the power. With this, both are as loud as the one was.
_FULL_POWER: Final = {"rematrix_volume": str(2**0.5)}

# Above 1, a sound can get louder than its numbers allow, and that would
# crackle. The limiter turns such moments down instead.
_LIMITER: Final = "limit=1:level=0:latency=1"

# A playlist names other files and addresses, and a stranger may have
# written it. So FFmpeg opens nothing itself. It only reads what Python
# has opened for it.
_NOTHING_ELSE: Final = {"protocol_whitelist": "none"}


class Readable(Protocol):
    """An open file, or anything else that gives bytes when asked."""

    def read(self, size: int, /) -> bytes:
        """Returns so many bytes or fewer. No bytes mean the end.

        It runs in a thread, so it may wait. Give it a time limit of its
        own, because nothing can stop it from outside.
        """
        ...


class Sound(AsyncGenerator[bytes]):
    """The sound of a file, as Opus frames of 20 ms.

    `open_file` makes it. It is an async generator, and its volume can
    change while it plays.
    """

    def __init__(self, file: "_File") -> None:
        """Takes the file. Use `open_file`."""
        self._file = file
        # Python itself closes a generator that nobody needs any more,
        # but not an object of this class.
        self._frames = file.play()

    @property
    def volume(self) -> float:
        """How loud it is: 0.5 for one half, 1 as in the file.

        A change counts for what is not read yet. In a call, people hear
        it about a second later. More than 1 cannot crackle, because the
        loudest moments stay as loud as a file can be.
        """
        return self._file.volume

    @volume.setter
    def volume(self, volume: float) -> None:
        _check_volume(volume)
        self._file.volume = volume

    @override
    async def asend(self, value: None, /) -> bytes:
        """Returns the next frame."""
        return await self._frames.asend(value)

    @override
    async def athrow(self, *error: Any) -> bytes:
        """Raises an error where the generator waits."""
        return await self._frames.athrow(*error)

    @override
    async def aclose(self) -> None:
        """Closes the file, also if nothing was read from it."""
        try:
            await self._frames.aclose()
        finally:
            await self._file.close()


def open_file(
    path: str | os.PathLike[str] | Readable,
    *,
    bitrate: int = 96_000,
    volume: float = 1.0,
) -> Sound:
    """Returns the sound of a file, as Opus frames of 20 ms.

    They have two channels and 48,000 samples a second. The file can
    have any format that FFmpeg knows, and a video works too. Damaged
    parts are skipped, with a warning in the log. Threads do the work,
    so the event loop stays free. Playlists do not work, because they
    could name any other file of this computer.

    The file closes at the end of the sound, or when this generator
    closes. After a `break`, call `aclose`, or use `contextlib.aclosing`
    around the loop.

    Example:
        await call.play(audio.open_file("song.mp3", volume=0.5))
        speech = await make_speech("Hello")  # The bytes of an MP3.
        await call.play(audio.open_file(io.BytesIO(speech)))

    Args:
        path: The file. A text is always a file on this computer, and
            never an address. An open file works too, and everything
            else with `read(size)`, such as `io.BytesIO(data)`. It is
            closed at the end.
        bitrate: The quality in bits per second, from 6,000 to 510,000.
            The default is 96,000. Discord's voice channels have 8,000
            to 96,000, and up to 384,000 with boosts.
        volume: How loud it is, from 0 to 2. For 50 %, write 0.5. You
            can change it later with `Sound.volume`.

    Returns:
        A generator of frames. It opens the file with the first one.

    Raises:
        OSError: There is no such file, or it cannot be opened.
        TypeError: This is neither a path nor an open file.
        ValueError: The bitrate or the volume is wrong, or nothing in
            the file can be played.
    """
    if not _LOWEST_BITRATE <= bitrate <= _HIGHEST_BITRATE:
        raise ValueError(
            f"The bitrate {bitrate:,} is not between {_LOWEST_BITRATE:,} and "
            f"{_HIGHEST_BITRATE:,} bits per second. Write 96_000 for 96 "
            "kbit/s."
        )
    _check_volume(volume)
    _check_file(path)
    return Sound(_File(path, bitrate=bitrate, volume=volume))


def _check_volume(volume: float) -> None:
    """Raises a `ValueError` for a volume that nobody can mean."""
    if not 0 <= volume <= _LOUDEST:
        raise ValueError(
            f"The volume {volume} is not between 0 and {_LOUDEST:g}. For 50 "
            "%, write 0.5."
        )


def _check_file(file: object) -> None:
    """Raises a `TypeError` for what cannot be read."""
    if isinstance(file, str | os.PathLike):
        return
    if isinstance(file, Buffer):
        advice = "Write io.BytesIO(data) around the bytes"
    elif isinstance(file, io.TextIOBase):
        advice = 'It is open for text. Write open(path, "rb")'
    elif inspect.iscoroutinefunction(getattr(file, "read", None)):
        advice = "Its `read` is async. Read everything, and give io.BytesIO"
    elif callable(getattr(file, "read", None)):
        return
    else:
        advice = "Give it a path, or something with `read(size)`"
    raise TypeError(
        f"open_file cannot read this {type(file).__name__}. {advice}."
    )


class _File:
    """The frames of one file. Threads take turns to use it."""

    def __init__(
        self,
        source: str | os.PathLike[str] | Readable,
        *,
        bitrate: int,
        volume: float,
    ) -> None:
        """Opens nothing yet, because that can take long."""
        self.volume = volume
        self._source = source
        self._frames = _encode(source, bitrate, lambda: self.volume)
        self._lock = threading.Lock()

    async def play(self) -> AsyncGenerator[bytes]:
        """Yields all frames, and closes the file at the end."""
        try:
            while frames := await asyncio.to_thread(self._read):
                for frame in frames:
                    yield frame
        finally:
            await self.close()

    async def close(self) -> None:
        """Closes the file. A second time changes nothing."""
        # A cancel must not stop this, or the file could stay open.
        await asyncio.shield(asyncio.to_thread(self._close))

    def _read(self) -> list[bytes]:
        """Returns the next frames, or none at the end."""
        with self._lock:
            return list(itertools.islice(self._frames, _FRAMES_AT_ONCE))

    def _close(self) -> None:
        """Closes the file as soon as no other thread reads it."""
        with self._lock:
            self._frames.close()
            close = getattr(self._source, "close", None)
            if callable(close):
                close()


class _Amplifier:
    """Changes how loud a sound is, with the filters of FFmpeg."""

    def __init__(self) -> None:
        """Builds the chain. It changes nothing at first."""
        self._graph = filters.Graph()
        self._level = 1.0
        self._volume = self._graph.add("volume", "1")
        self._graph.link_nodes(
            self._graph.add_abuffer(
                sample_rate=_RATE, format="s16", layout="stereo"
            ),
            self._volume,
            self._graph.add("alimiter", _LIMITER),
            self._graph.add("aformat", "sample_fmts=s16"),
            self._graph.add("abuffersink"),
        ).configure()

    def change(
        self, sound: av.AudioFrame | None, level: float
    ) -> Generator[av.AudioFrame]:
        """Yields what is ready. `None` asks for all that is inside."""
        if level != self._level:
            self._level = level
            self._volume.process_command("volume", str(level))
        self._graph.push(sound)
        with contextlib.suppress(BlockingIOError, EOFError):
            while isinstance(ready := self._graph.pull(), av.AudioFrame):
                yield ready


def _encode(
    source: str | os.PathLike[str] | Readable,
    bitrate: int,
    read_volume: Callable[[], float],
) -> Generator[bytes]:
    """Turns the sound of a file into Opus, bit by bit."""
    encoder = av.AudioCodecContext.create("libopus", "w")
    encoder.bit_rate = bitrate
    encoder.format = "s16"
    encoder.layout = "stereo"
    encoder.sample_rate = _RATE
    name = _find_name(source)
    with _open(source) as file, _look_into(file, name) as container:
        sounds = _convert(_decode(name, container))
        for sound in _adjust(sounds, read_volume):
            yield from map(bytes, encoder.encode(sound))
        # This asks for what is still inside.
        yield from map(bytes, encoder.encode(None))


def _find_name(source: str | os.PathLike[str] | Readable) -> str:
    """Returns what errors and the log call this file."""
    if isinstance(source, str | os.PathLike):
        return os.fspath(source)
    # An open file knows its path. Something in memory has only a class.
    return str(getattr(source, "name", type(source).__name__))


def _open(
    source: str | os.PathLike[str] | Readable,
) -> contextlib.AbstractContextManager[Readable]:
    """Opens a path. What is open already closes in `_File`."""
    if isinstance(source, str | os.PathLike):
        # FFmpeg has a buffer of its own. A second one would make a pipe
        # wait until it is full.
        return open(source, "rb", buffering=0)
    return contextlib.nullcontext(source)


def _look_into(file: Readable, name: str) -> containers.InputContainer:
    """Lets FFmpeg find out by itself what is in a file."""
    try:
        return av.open(file, "r", container_options=_NOTHING_ELSE)
    except (EOFError, ValueError, OSError) as error:
        # In an empty file, FFmpeg looks before the start. The system
        # calls that EINVAL. Other errors are about the disk.
        if isinstance(error, OSError) and error.errno != errno.EINVAL:
            raise
        raise ValueError(
            f"FFmpeg finds no sound in {name}. It must be the sound itself, "
            f"because playlists do not work. {error}"
        ) from error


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
    for (channels, *_), alike in itertools.groupby(sounds, _describe):
        options = _FULL_POWER if channels == 1 else None
        resampler = av.AudioResampler("s16", "stereo", _RATE, options=options)
        # `None` at the end asks for what is still inside.
        for sound in itertools.chain(alike, [None]):
            yield from resampler.resample(sound)


def _adjust(
    sounds: Iterable[av.AudioFrame], read_volume: Callable[[], float]
) -> Generator[av.AudioFrame]:
    """Makes the sound as loud as it should be at this moment.

    As long as nobody changes anything, it goes past the filters.
    """
    amplifier: _Amplifier | None = None
    for sound in sounds:
        level = read_volume()
        if amplifier is None and level != 1:
            amplifier = _Amplifier()
        if amplifier is None:
            yield sound
        else:
            yield from amplifier.change(sound, level)
    if amplifier is not None:
        yield from amplifier.change(None, read_volume())


def _describe(sound: av.AudioFrame) -> tuple[int, str, str, int]:
    """Returns what a resampler wants to be always the same.

    The first number says how many channels there are.
    """
    layout = sound.layout
    return (
        layout.nb_channels,
        layout.name,
        sound.format.name,
        sound.sample_rate,
    )
