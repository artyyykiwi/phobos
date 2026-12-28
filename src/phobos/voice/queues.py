"""Plays one sound after the other."""

import asyncio
import collections
from collections.abc import AsyncGenerator, AsyncIterable, Iterable
import inspect
import logging
import types
from typing import Final, Protocol, Self, runtime_checkable

import msgspec

from phobos import errors
from phobos.voice.sound import sources

_log = logging.getLogger(__name__)

_LOUDEST: Final = 2.0


class Call(Protocol):
    """What a `Player` needs to know of a call.

    A `VoiceClient` has all of it. For a test of your own bot, a small
    class with these four names is enough.
    """

    @property
    def is_paused(self) -> bool:
        """Whether a `pause` waits for its `resume`."""
        ...

    def pause(self) -> None:
        """Stops the sound at once."""
        ...

    def resume(self) -> None:
        """Goes on where it was."""
        ...

    async def play(self, source: AsyncIterable[bytes]) -> None:
        """Plays a sound until it ends. A cancel stops it."""
        ...


@runtime_checkable
class _Adjustable(Protocol):
    """A sound that can get louder, such as an `audio.Sound`."""

    volume: float


class Song(msgspec.Struct, frozen=True, eq=False):
    """One sound in a `Player`."""

    source: AsyncIterable[bytes]
    title: str | None = None
    volume: float | None = None
    """How loud the source was when it came. `None` if it cannot
    change."""


class Player:
    """A queue for one call. It plays what you add, one after the other.

    The sounds play inside of `async with`. At its end, the player stops
    at once and closes everything that is left. So wait for the end of
    the queue with `wait`.

    A sound that fails goes to the log, and the next one starts. When
    the call is over, the player is too, and `wait` raises the error.

    The queue lives in memory, so it is gone after a restart.

    Example:
        async with voice.Player(call) as player:
            player.add(audio.open_file("one.mp3"), title="one")
            player.add(audio.open_file("two.mp3"), title="two")
            await player.wait()
    """

    def __init__(self, call: Call) -> None:
        """Starts with an empty queue, and plays inside of `async with`.

        Args:
            call: Where the sounds go. Nothing else may play there in
                the meantime.
        """
        self._call = call
        self._volume = 1.0
        self._now: Song | None = None
        self._waiting = collections.deque[Song]()
        self._leftover: list[Song] = []  # Out of the queue, but open.

        self._task: asyncio.Task[None] | None = None
        self._music: asyncio.Task[None] | None = None
        self._has_news = asyncio.Event()
        self._is_quiet = asyncio.Event()
        self._is_quiet.set()
        self._is_over = False
        self._goes_on = False
        self._error: Exception | None = None

    @property
    def now(self) -> Song | None:
        """What plays now, also during a pause."""
        return self._now

    @property
    def waiting(self) -> tuple[Song, ...]:
        """What comes after it, the next one first."""
        return tuple(self._waiting)

    @property
    def is_paused(self) -> bool:
        """Whether a `pause` waits for its `resume`."""
        return self._call.is_paused

    @property
    def volume(self) -> float:
        """How loud everything is: 0.5 for one half, 1 for no change.

        It counts for all sounds, also for later ones. People hear a
        change about a second later. A file that was opened with a
        `volume` of its own keeps it, and both count.

        Only a sound that has a `volume` can change, such as one from
        `audio.open_file`. For any other, the log says so.
        """
        return self._volume

    @volume.setter
    def volume(self, volume: float) -> None:
        if not 0 <= volume <= _LOUDEST:
            raise ValueError(
                f"The volume {volume} is not between 0 and {_LOUDEST:g}. For "
                "50 %, write 0.5."
            )
        self._volume = volume
        self._adjust([self._now] if self._now else [])
        self._adjust(self._waiting)

    async def __aenter__(self) -> Self:
        """Starts the player.

        Raises:
            errors.AlreadyUsedError: The player was used before.
        """
        if self._task is not None:
            raise errors.AlreadyUsedError(
                "Player works for one `async with` only. Make a new one."
            )
        self._task = asyncio.create_task(self._run(), name="Player")
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Stops the sound, and closes everything that is left."""
        if self._task is None:
            return
        if kind is None and (self._now or self._waiting):
            _log.info(
                "The player ended before its queue. To hear everything, "
                "write `await player.wait()` at the end of its `async with`."
            )
        self._is_over = True
        self.stop()
        try:
            await asyncio.wait([self._task])
        finally:
            self._task.cancel()  # Somebody is in a hurry.

    def add(
        self, source: AsyncIterable[bytes], *, title: str | None = None
    ) -> None:
        """Puts a sound at the end of the queue.

        From now on, the player closes it. If this raises, the sound is
        still yours.

        Args:
            source: The same as for `VoiceClient.play`, such as
                `audio.open_file("song.mp3")`.
            title: A name for people and for the log.

        Raises:
            errors.NotConnectedError: There is no `async with` around.
            errors.VoiceClosedError: The call is over.
            TypeError: This is no sound, but the name of a file, for
                example.
            ValueError: The same sound is in the queue already.
        """
        self._check()
        sources.check_source(source)
        if any(
            song.source is source
            for song in (self._now, *self._waiting)
            if song
        ):
            raise ValueError(
                "This sound is in the queue already, and it can play only "
                "once. Open the file again to hear it twice."
            )
        volume = source.volume if isinstance(source, _Adjustable) else None
        song = Song(source, title, volume)
        self._adjust([song])
        self._waiting.append(song)
        self._is_quiet.clear()
        self._has_news.set()

    def skip(self) -> None:
        """Ends the sound that plays now, and the next one starts.

        It ends a pause too.
        """
        self._goes_on = True
        self._has_news.set()
        if self._music is not None:
            self._music.cancel()

    def stop(self) -> None:
        """Ends the sound and empties the queue.

        The bot stays in the call, and `add` starts anew.
        """
        self._leftover += self._waiting
        self._waiting.clear()
        self.skip()

    def pause(self) -> None:
        """Stops the sound at once. `resume` goes on where it was.

        Raises:
            errors.VoiceClosedError: The call is over.
        """
        self._goes_on = False
        self._call.pause()

    def resume(self) -> None:
        """Goes on after a `pause`. Without one, it changes nothing.

        Raises:
            errors.VoiceClosedError: The call is over.
        """
        self._call.resume()

    async def wait(self) -> None:
        """Waits until nothing plays and nothing waits.

        With an endless sound, or during a pause, that can take forever.

        Let the `async with` end right after it, without another `await`
        between. Whoever calls `add` in the meantime would lose a sound,
        because the end of the block closes it.

        Raises:
            errors.NotConnectedError: There is no `async with` around.
            errors.VoiceClosedError: The call is over.
        """
        self._check()
        # Until this task goes on, another one can `add` a sound.
        while not self._is_quiet.is_set():
            await self._is_quiet.wait()
        if self._error is not None:
            raise self._error

    def _check(self) -> None:
        """Raises if nothing can play here any more, or not yet."""
        if self._error is not None:
            raise self._error
        if self._task is None or self._is_over:
            raise errors.NotConnectedError(
                "Player does not run. Use it inside "
                "`async with voice.Player(call) as player:`."
            )

    def _adjust(self, songs: Iterable[Song]) -> None:
        """Gives some sounds the volume of the player."""
        for song in songs:
            if (
                isinstance(song.source, _Adjustable)
                and song.volume is not None
            ):
                volume = song.volume * self._volume
                song.source.volume = min(volume, _LOUDEST)
            elif self._volume != 1:
                _log.warning(
                    "%s stays as loud as it is, because its source has no "
                    "`volume`. audio.open_file makes one that has.",
                    _describe(song),
                )

    async def _run(self) -> None:
        """Works through the queue, until the call or the block ends."""
        try:
            while not self._is_over:
                # Closing old sounds can take long. What `skip` or the
                # end of the block say meanwhile must still count.
                self._has_news.clear()
                await self._tidy_up()
                self._end_pause()
                if self._waiting:
                    await self._play(self._waiting.popleft())
                else:
                    self._is_quiet.set()
                    await self._has_news.wait()
        except errors.PhobosError as error:
            self._error = error
            # The call itself has told the log why it is over.
            if not isinstance(error, errors.VoiceClosedError):
                _log.error("The player stopped. %s", error)
        finally:
            self._leftover += self._waiting
            self._waiting.clear()
            self._end_pause()
            await self._tidy_up()
            self._is_quiet.set()

    async def _play(self, song: Song) -> None:
        """Plays one sound to its end, or until somebody skips it.

        Raises:
            errors.PhobosError: The call cannot play any more.
        """
        self._now = song
        self._leftover.append(song)  # Until `_perform` cares for it.
        music = asyncio.create_task(self._perform(song))
        self._music = music
        try:
            await asyncio.wait([music])
        finally:
            music.cancel()  # Only if somebody has cancelled the player.
            self._now = self._music = None
        if music.cancelled():
            if not music.cancelling():
                _log.error(
                    "%s ended, because it waited for something that somebody "
                    "cancelled",
                    _describe(song),
                )
            return
        error = music.exception()
        # `_read` keeps the errors of the source, so this one is not
        # from there.
        if isinstance(error, errors.PhobosError):
            raise error
        if error is not None:
            _log_failure(song, error)

    async def _perform(self, song: Song) -> None:
        """Gives one sound to the call, and closes it after that."""
        self._leftover.remove(song)
        frames = _read(song)
        try:
            await self._call.play(frames)
        finally:
            # After a second cancel, the call may still work with it.
            # Then `_read` closes it, and nobody else can.
            if inspect.getasyncgenstate(frames) != inspect.AGEN_RUNNING:
                await _close(song, song.source)

    def _end_pause(self) -> None:
        """Lets the next sound begin at once, if somebody wants that.

        `skip` cannot do it itself. The old sound would go on for a
        moment.
        """
        if self._goes_on:
            self._goes_on = False
            if self._call.is_paused:
                self._call.resume()

    async def _tidy_up(self) -> None:
        """Closes what does not play any more, or never did."""
        while self._leftover:
            song = self._leftover.pop(0)
            await _close(song, song.source)


async def _read(song: Song) -> AsyncGenerator[bytes]:
    """Yields the frames of a sound. Its error ends only this sound.

    So whatever `Call.play` still raises is about the call.
    """
    frames = aiter(song.source)
    try:
        async for frame in frames:
            yield frame
    except Exception as error:  # Any code can be in there.
        _log_failure(song, error)
    finally:
        await _close(song, frames)


async def _close(song: Song, source: AsyncIterable[bytes]) -> None:
    """Closes a sound. Its error ends nothing else."""
    try:
        await sources.close(source)
    except Exception as error:  # Any code can be in there.
        _log_failure(song, error)


def _log_failure(song: Song, error: BaseException) -> None:
    """Explains why a sound ended too early."""
    _log.error(
        "%s failed, so the player goes on without it",
        _describe(song),
        exc_info=error,
    )


def _describe(song: Song) -> str:
    """Names a sound for the log."""
    kind = type(song.source).__name__
    function = getattr(song.source, "__qualname__", kind)
    return function if song.title is None else repr(song.title)
