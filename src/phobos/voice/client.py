"""A call, as the user sees it."""

import asyncio
from collections.abc import AsyncIterable, AsyncIterator
import logging
import types
from typing import Final, Never, Self

from phobos import errors
from phobos import models
from phobos.voice import connection
from phobos.voice import sessions
from phobos.voice import threads
from phobos.voice import views
from phobos.voice.gateway import sockets
from phobos.voice.sound import packets
from phobos.voice.sound import sources
from phobos.voice.sound import tracks

_log = logging.getLogger(__name__)

# The bot was removed, or the channel was. That is no mistake.
_BY_PEOPLE: Final = frozenset({4014, 4022})


class VoiceClient:
    """One call. It sends sound, and it hears the others.

    No sound leaves without end-to-end encryption, so only the people in
    the call can hear it. The silence after each sound is the exception:
    five times the same three bytes, which tell nothing.

    The call runs in its own thread, and it has up to one second of
    sound in advance. If your program blocks the event loop for longer,
    the others hear a hole. One long call of a function that is written
    in C, such as `sorted` with a very long list, stops all threads, so
    that makes a hole at once. The log tells you about both.

    When the call is over, every method raises an error. Then join
    again, because Discord wants a new session.

    Example:
        async with VoiceClient(session) as call:
            async with asyncio.timeout(300):
                await call.wait_until_encrypted()
            await call.play(audio.open_file("song.mp3"))
    """

    def __init__(self, session: sessions.VoiceSession) -> None:
        """Prepares the call. Nothing connects before `async with`.

        Args:
            session: What `Handshake.feed` returned.
        """
        self.is_over: bool = False
        """Whether the call has ended, for any reason. Then `join` lets
        the bot into a new one, even if this `async with` goes on."""

        self._session = session
        self._view = views.CallView()
        self._tracks = asyncio.Queue[tracks.Track]()
        self._track: tracks.Track | None = None
        self._thread: threads.LoopThread | None = None
        self._is_open = False
        self._is_paused = False

    @property
    def members(self) -> frozenset[models.Snowflake]:
        """The people in the call, without the bot itself."""
        return self._view.members

    @property
    def privacy_code(self) -> str | None:
        """30 digits that are the same for all who share the keys.

        Discord's app shows them as the Voice Privacy Code. Compare them
        with somebody in the call, but not over Discord. If they stay
        different, you do not share the same keys, and somebody may
        stand between you. If they are the same, nobody does. But they
        do not say who else has the keys, so look at `members` too.

        They change when somebody joins or leaves. This is `None` while
        there are no keys, and for a moment when a new group starts.
        """
        return self._view.privacy_code

    @property
    def is_paused(self) -> bool:
        """Whether a `pause` waits for its `resume`."""
        if "is_paused" in vars(self):
            own: bool = vars(self)["is_paused"]
            return own
        return self._is_paused

    @is_paused.setter
    def is_paused(self, value: Never) -> None:
        # A subclass from before 0.0.4 may have its own attribute.
        if type(self) is VoiceClient:
            raise AttributeError(
                "is_paused only tells you something. Write call.pause() or "
                "call.resume()."
            )
        vars(self)["is_paused"] = value

    async def __aenter__(self) -> Self:
        """Starts to connect in the background.

        Raises:
            errors.AlreadyUsedError: The client was used before.
        """
        if self._thread is not None:
            raise errors.AlreadyUsedError(
                "VoiceClient works for one `async with` only. Each call "
                "needs a new session and a new client."
            )
        user = threads.Loop(asyncio.get_running_loop())
        self._thread = threads.LoopThread(self._run(user))
        self._is_open = True
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Leaves the call, and waits until its thread has ended."""
        self._is_open = False
        self._end(_not_connected())
        if self._thread is not None:
            await self._thread.stop()

    def __aiter__(self) -> AsyncIterator[packets.Packet]:
        """Listens to everyone, from now on.

        Each loop hears everything that is said while it runs, and
        nothing from before. The packets come in the order in which they
        arrive. `Packet.number` shows if one is late or missing.

        Raises:
            errors.VoiceClosedError: The call is over. The loop raises
                it, after the last sound.
            errors.NotConnectedError: There is no `async with` around.
        """
        self._find_thread()
        return self._view.listen()

    async def wait_until_encrypted(self) -> None:
        """Waits until the others can hear the bot.

        This can take forever, so put `asyncio.timeout` around it. While
        the bot is alone in the call, there is nobody to share the keys
        with. And a call can be without end-to-end encryption, because
        Discord does not promise it for stage channels. Then the log
        says so.

        Raises:
            errors.VoiceClosedError: The call is over.
            errors.NotConnectedError: There is no `async with` around.
        """
        self._find_thread()
        await self._view.wait_until_encrypted()

    def pause(self) -> None:
        """Stops the sound at once. `resume` goes on where it was.

        `play` waits in the meantime, also one that starts later. A
        second `pause` changes nothing.

        Raises:
            errors.VoiceClosedError: The call is over.
            errors.NotConnectedError: There is no `async with` around.
        """
        self._hold(True)

    def resume(self) -> None:
        """Goes on after a `pause`. Without one, it changes nothing.

        Raises:
            errors.VoiceClosedError: The call is over.
            errors.NotConnectedError: There is no `async with` around.
        """
        self._hold(False)

    async def play(self, source: AsyncIterable[bytes]) -> None:
        """Plays a sound until it ends. Cancelling stops it.

        It waits while there is no end-to-end encryption, so a song goes
        on when somebody comes back into an empty call. In a call that
        never gets it, this waits forever, as `wait_until_encrypted`
        explains. So await that first, with `asyncio.timeout` around it.
        `join` does that for you.

        Args:
            source: Opus frames of 20 ms, with 48,000 samples a second.
                `audio.open_file` makes them. They are read about one
                second ahead. A generator is closed at the end.

        Raises:
            errors.VoiceClosedError: The call is over.
            errors.AlreadyUsedError: Something else is still playing.
            errors.NotConnectedError: There is no `async with` around.
            TypeError: This is no sound, but the name of a file, for
                example.
            ValueError: The first frame is no Opus frame of 20 ms.
        """
        voice = self._find_live_thread()
        sources.check_source(source)
        if self._track is not None:
            raise errors.AlreadyUsedError(
                "This call plays something already. Wait for the first "
                "`play`, or cancel its task."
            )
        user = threads.Loop(asyncio.get_running_loop())
        self._track = tracks.Track(
            user=user, voice=voice, is_paused=self._is_paused
        )
        voice.call(self._tracks.put_nowait, self._track)
        try:
            await self._track.play(source)
        finally:
            self._track = None

    async def _run(self, user: threads.Loop) -> None:
        """Works on the call. Only this runs in the other thread."""
        channel_id = self._session.channel_id
        reason: Exception = errors.VoiceClosedError(
            "Its thread stopped. The output of your program says why."
        )
        try:
            async with sockets.connect(self._session.url) as socket:
                await connection.Connection(
                    socket,
                    self._session,
                    tracks=self._tracks,
                    view=self._view,
                    user=user,
                ).run()
        except Exception as error:
            if (
                isinstance(error, errors.VoiceClosedError)
                and error.code in _BY_PEOPLE
            ):
                _log.info("Channel %d: %s", channel_id, error)
            # Only our own errors explain themselves.
            elif isinstance(error, errors.PhobosError):
                _log.error("Channel %d: %s", channel_id, error)
            else:
                _log.exception("The call in channel %d failed", channel_id)
            reason = error
        except asyncio.CancelledError:
            _log.info("Left the call in channel %d", channel_id)
            raise
        finally:
            user.call(self._end, reason)

    def _end(self, error: Exception) -> None:
        """Gives an error to everything that waits for the call."""
        self.is_over = True
        self._is_paused = False
        self._view.end(error)
        if self._track is not None:
            self._track.end(error)

    def _find_thread(self) -> threads.LoopThread:
        """Returns the call's thread, if there is an `async with`."""
        if self._thread is None or not self._is_open:
            raise _not_connected()
        return self._thread

    def _find_live_thread(self) -> threads.LoopThread:
        """Returns the thread of a call that is not over yet."""
        thread = self._find_thread()
        if self._view.error is not None:
            raise self._view.error
        return thread

    def _hold(self, is_on: bool) -> None:
        """Pauses the sound of now and of later, or ends the pause."""
        thread = self._find_live_thread()
        self._is_paused = is_on
        if self._track is not None:
            thread.call(self._track.hold, is_on)


def _not_connected() -> errors.NotConnectedError:
    """Explains how to use the client."""
    return errors.NotConnectedError(
        "VoiceClient is not connected. Use it inside "
        "`async with VoiceClient(...) as call:`."
    )
