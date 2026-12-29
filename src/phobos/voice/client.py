"""A call, as the user sees it."""

import asyncio
from collections.abc import AsyncIterable, AsyncIterator
import logging
import types
from typing import Any, Final, Never, NoReturn, Self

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

_MOVE_SECONDS: Final = 3.0
"""How much later the news of a move can come than the end of the call.

Discord sends them on two lines.
"""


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
    again, because Discord wants a new session. With `follow=True`, the
    call can also go on with one, after a `move`.

    Example:
        async with VoiceClient(session) as call:
            async with asyncio.timeout(300):
                await call.wait_until_encrypted()
            await call.play(audio.open_file("song.mp3"))
    """

    def __init__(
        self, session: sessions.VoiceSession, *, follow: bool = False
    ) -> None:
        """Prepares the call. Nothing connects before `async with`.

        Args:
            session: What `Handshake.feed` returned.
            follow: Whether you call `move` when `Handshake.feed`
                returns another session. After the end of a connection,
                the call then waits a few seconds for that.
        """
        self.is_over: bool = False
        """Whether the call has ended, for any reason. Then `join` lets
        the bot into a new one, even if this `async with` goes on."""

        self.channel_id: models.Snowflake = session.channel_id
        """Where the call is now. Only a call that follows a move can
        change it. It changes before a loop over the call gets the first
        packet from the new channel. A slow loop can still get some
        packets from the old one after that."""

        self._session = session
        self._follows = follow
        self._moves = asyncio.Queue[sessions.VoiceSession | None]()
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

    def move(self, session: sessions.VoiceSession | None) -> None:
        """Goes on in another channel, or with another voice server.

        `voice.join` does this for you. It returns at once. What plays
        goes on where it was, as soon as the others there can hear it.
        Until then, `members` is empty.

        Args:
            session: What `Handshake.feed` returned. `None` says that
                the bot has left the voice channels of the server, so
                nobody needs to wait for a session.

        Raises:
            errors.VoiceClosedError: The call is over.
            errors.NotConnectedError: There is no `async with` around.
            ValueError: This is no session, or the call was made without
                `follow=True`.
        """
        if not self._follows:
            raise ValueError(
                "This call does not follow a move. Make it with "
                "voice.VoiceClient(session, follow=True)."
            )
        _check_session(session)
        self._find_live_thread().call(self._moves.put_nowait, session)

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
        session = self._session
        reason: Exception = errors.VoiceClosedError(
            "Its thread stopped. The output of your program says why."
        )
        try:
            while True:
                newer = await self._use(session, user)
                _log_move(session, newer)
                session = newer
                user.call(self._arrive, session.channel_id)
        except Exception as error:
            channel_id = session.channel_id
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
            _log.info("Left the call in channel %d", session.channel_id)
            raise
        finally:
            user.call(self._end, reason)

    async def _use(
        self, session: sessions.VoiceSession, user: threads.Loop
    ) -> sessions.VoiceSession:
        """Uses one session, until there is a newer one.

        Raises:
            Exception: Why the call is over.
        """
        work = asyncio.create_task(self._connect(session, user))
        news = asyncio.create_task(self._moves.get())
        try:
            await asyncio.wait(
                {work, news}, return_when=asyncio.FIRST_COMPLETED
            )
            if self._follows and not news.done():
                await asyncio.wait({news}, timeout=_MOVE_SECONDS)
            newer = news.result() if news.done() else None
            if newer is not None:
                return newer
            # The bot has left, or nobody knows more. Discord ends the
            # connection, and says why.
            return await work
        finally:
            await _end(work, news)

    async def _connect(
        self, session: sessions.VoiceSession, user: threads.Loop
    ) -> NoReturn:
        """Opens a connection, and raises why it has ended."""
        async with sockets.connect(session.url) as socket:
            await connection.Connection(
                socket,
                session,
                tracks=self._tracks,
                view=self._view,
                user=user,
            ).run()

    def _arrive(self, channel_id: models.Snowflake) -> None:
        """Forgets the old channel. Nobody is known in the new one."""
        self.channel_id = channel_id
        self._view.show_members(frozenset())
        self._view.show_encryption(False, None)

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


async def _end(*tasks: asyncio.Task[Any]) -> None:
    """Cancels some tasks, and always waits until they are over.

    The goodbye can take a moment. A cancel meanwhile means that nobody
    has time for it, so it goes on to the tasks. Without the wait, the
    loop would close while the connection is still open.
    """
    is_in_a_hurry = False
    for task in tasks:
        task.cancel()
    while not all(task.done() for task in tasks):
        try:
            await asyncio.wait(tasks)
        except asyncio.CancelledError:
            is_in_a_hurry = True
            for task in tasks:
                task.cancel()
    if is_in_a_hurry:
        raise asyncio.CancelledError


def _check_session(session: object) -> None:
    """Refuses the ID of a channel, which many try first.

    Raises:
        ValueError: This is no session.
    """
    if session is not None and not isinstance(session, sessions.VoiceSession):
        raise ValueError(
            "To move, a call needs the VoiceSession that `Handshake.feed` "
            f"returned, and this is a {type(session).__name__}."
        )


def _log_move(
    before: sessions.VoiceSession, after: sessions.VoiceSession
) -> None:
    """Says where the call goes on."""
    if before.channel_id == after.channel_id:
        _log.info(
            "Discord has changed the voice server of the channel %d, and the "
            "call goes on",
            after.channel_id,
        )
        return
    _log.info(
        "Somebody has moved the bot from the channel %d to the channel %d, "
        "and the call goes on there",
        before.channel_id,
        after.channel_id,
    )


def _not_connected() -> errors.NotConnectedError:
    """Explains how to use the client."""
    return errors.NotConnectedError(
        "VoiceClient is not connected. Use it inside "
        "`async with VoiceClient(...) as call:`."
    )
