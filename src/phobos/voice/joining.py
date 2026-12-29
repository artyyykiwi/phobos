"""Goes into a voice channel, and always out of it again."""

import asyncio
from collections.abc import AsyncGenerator, Callable, Coroutine, Generator
import contextlib
import logging
from typing import Any, Final, Protocol, runtime_checkable

from phobos import errors
from phobos import events
from phobos.voice import client
from phobos.voice import sessions

_log = logging.getLogger(__name__)

_ANSWER_SECONDS: Final = 10.0
"""Discord answers in a moment, or never."""

_NEWER_SECONDS: Final = 1.0
"""How much later the right ticket can come, after an old one failed."""


class _Place:
    """The one place that a bot has in the calls of a server."""

    def __init__(self) -> None:
        """Starts while the bot is on its way."""
        self.call: client.VoiceClient | None = None

        self.is_lost = False
        """Whether a newer `join` has it, because the call was over."""


_taken: Final = dict[tuple[int, int], _Place]()
"""The bots that are in a call or on their way, each with its server.

Discord lets a bot into one call of a server. A second `join` would end
the first one without a word.
"""


class Gateway(Protocol):
    """What asks Discord for a call. Every gateway of Phobos can."""

    async def update_voice_state(
        self,
        guild_id: int,
        channel_id: int | None,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> None:
        """Joins a voice channel, or leaves with `None`."""
        ...


@runtime_checkable
class _Observable(Protocol):
    """A gateway that also says whether Discord listens to it."""

    @property
    def is_connected(self) -> bool: ...


class Subscriber(Protocol):
    """What brings the events. A `listeners.Dispatcher` can."""

    def subscribe[E: events.Event](
        self,
        event_type: type[E],
        function: Callable[[E], Coroutine[Any, Any, object]],
    ) -> Callable[[], None]:
        """Calls the function for each event, until somebody removes it.

        Returns:
            A function that removes it.
        """
        ...


@contextlib.asynccontextmanager
async def join(
    gateway: Gateway,
    dispatcher: Subscriber,
    *,
    user_id: int,
    guild_id: int,
    channel_id: int,
    seconds: float | None = 60,
    self_mute: bool = False,
    self_deaf: bool = False,
    follow: bool = False,
) -> AsyncGenerator[client.VoiceClient]:
    """Joins a voice channel for the time of an `async with`.

    It starts when everybody in the channel can hear the bot, with
    end-to-end encryption. At the end the bot leaves, also after an
    error or a cancel. A whole bot has the shorter `bot.Bot.join_call`.

    When somebody moves the bot or throws it out, or the line breaks,
    the call is over. Everything that waits for the call then raises an
    `errors.VoiceClosedError`, and the bot leaves the server's voice
    channels. Join again if you want to go on. That works as soon as the
    call is over, even if its `async with` has not ended yet.

    With `follow=True`, a move does not end the call. The song goes on
    in the other channel, and `VoiceClient.channel_id` says where that
    is. A bot that keeps what people say must look at it, because the
    people there may not know about it.

    The events must arrive while this waits. So do not call it in the
    loop that hands the events to the dispatcher, but in a task of its
    own. A handler of the dispatcher is one already.

    Example:
        async with voice.join(
            client, dispatcher, user_id=me, guild_id=1, channel_id=2
        ) as call:
            await call.play(audio.open_file("song.mp3"))

    Args:
        gateway: What asks Discord, such as a `gateway.GatewayClient`.
            It needs the intent `GUILD_VOICE_STATES`.
        dispatcher: What brings the two events with the answer, such as
            a `listeners.Dispatcher`.
        user_id: The bot itself, for example `Ready.user.id`.
        guild_id: The server.
        channel_id: The voice channel. If the bot is in another one of
            this server, it leaves that one.
        seconds: How long to wait for the keys of the encryption. They
            come with the first person, so in an empty channel this is
            how long the bot waits for somebody. `None` means forever.
        self_mute: Whether the bot shows that it does not speak.
        self_deaf: Whether the bot shows that it does not listen.
        follow: Whether the call goes on when somebody moves the bot, or
            when Discord changes the voice server.

    Yields:
        The call.

    Raises:
        errors.AlreadyUsedError: The bot is in a call of this server
            already, or on its way.
        errors.VoiceClosedError: Discord did not let the bot in, nobody
            came, or the call ended.
        ValueError: The channel is missing.
    """
    _check_channel(channel_id)
    with _reserve(user_id=user_id, guild_id=guild_id) as place:
        # If the bot is in the channel already, such as after a call
        # that nobody has left, Discord does not answer the next step.
        await gateway.update_voice_state(guild_id, None)
        try:
            async with contextlib.AsyncExitStack() as ending:
                tickets = _Tickets(
                    user_id=user_id,
                    guild_id=guild_id,
                    channel_id=None if follow else channel_id,
                )
                with contextlib.ExitStack() as hearing:
                    hearing.enter_context(_hear(dispatcher, tickets))
                    await gateway.update_voice_state(
                        guild_id,
                        channel_id,
                        self_mute=self_mute,
                        self_deaf=self_deaf,
                    )
                    answers = tickets.answers
                    session = await _wait_for_answer(
                        answers, gateway, channel_id
                    )
                    call = await _connect(
                        session, answers, ending, seconds, follow=follow
                    )
                    if follow:
                        tickets.follow(call)
                        # The call ends before the news stop.
                        ending.push(hearing.pop_all())
                # Only from here on can a newer `join` take the place.
                place.call = call
                yield call
        finally:
            # After a newer `join`, this goodbye would end its call.
            if not place.is_lost:
                await _leave(gateway, guild_id)


def _check_channel(channel_id: object) -> None:
    """Refuses `None`, because Discord would take it for a goodbye.

    Raises:
        ValueError: This is no ID.
    """
    if not isinstance(channel_id, int):
        raise ValueError(
            "To join, Phobos needs the ID of a voice channel, and this is a "
            f"{type(channel_id).__name__}. If it is from a VoiceState, the "
            "person is in no voice channel now."
        )


@contextlib.contextmanager
def _reserve(*, user_id: int, guild_id: int) -> Generator[_Place]:
    """Makes sure that the bot is in one call of a server only.

    A call that is over gives its place away, because its block can go
    on for a long time, such as in the scope of a plugin.

    Raises:
        errors.AlreadyUsedError: It is in one already.
    """
    key = (int(user_id), int(guild_id))
    before = _taken.get(key)
    if before is not None:
        if before.call is None or not before.call.is_over:
            raise errors.AlreadyUsedError(
                f"The bot is in a call of the server {guild_id} already, or "
                "on its way. Discord allows one call for each server. Keep a "
                "voice.Player for it, and give it the next song with "
                "`player.add(...)`. For another channel, let the first "
                "`async with` end before. While the bot is still on its way, "
                "there is no player yet. So catch this error, and ask the "
                "person to try again in a moment."
            )
        before.is_lost = True
    place = _taken[key] = _Place()
    try:
        yield place
    finally:
        if not place.is_lost:
            del _taken[key]


class _Tickets:
    """Takes the tickets of a bot out of the events."""

    def __init__(
        self, *, user_id: int, guild_id: int, channel_id: int | None
    ) -> None:
        """Starts without a ticket.

        Args:
            user_id: The bot.
            guild_id: The server.
            channel_id: Which tickets count. `None` takes those of every
                channel.
        """
        self.answers = asyncio.Queue[sessions.VoiceSession]()
        """The tickets for a call that is not there yet."""

        self._user_id = user_id
        self._guild_id = guild_id
        self._channel_id = channel_id
        self._handshake = sessions.Handshake(
            user_id=user_id, guild_id=guild_id
        )
        self._newest: sessions.VoiceSession | None = None
        self._call: client.VoiceClient | None = None

    def follow(self, call: client.VoiceClient) -> None:
        """Gives all tickets to a call from now on."""
        self._call = call
        while not self.answers.empty():
            self._pass_on(self.answers.get_nowait())

    async def hear(
        self, event: events.VoiceStateUpdate | events.VoiceServerUpdate
    ) -> None:
        """Looks at an event."""
        if self._is_goodbye(event):
            self._newest = None
            if self._call is not None:
                self._pass_on(None)
        session = self._handshake.feed(event)
        # Discord may say it twice, such as after a short outage.
        if session is None or session == self._newest:
            return
        if self._channel_id in (None, session.channel_id):
            self._newest = session
            self._pass_on(session)

    def _is_goodbye(
        self, event: events.VoiceStateUpdate | events.VoiceServerUpdate
    ) -> bool:
        """Whether the bot has left all voice channels of the server."""
        return (
            isinstance(event, events.VoiceStateUpdate)
            and event.user_id == self._user_id
            and event.guild_id == self._guild_id
            and event.channel_id is None
        )

    def _pass_on(self, session: sessions.VoiceSession | None) -> None:
        """Gives a ticket to whoever waits for it."""
        if self._call is None:
            if session is not None:
                self.answers.put_nowait(session)
        elif not self._call.is_over:
            self._call.move(session)


@contextlib.contextmanager
def _hear(dispatcher: Subscriber, tickets: _Tickets) -> Generator[None]:
    """Gives the two events with a ticket to who collects them."""
    with contextlib.ExitStack() as ending:
        hear = tickets.hear
        ending.callback(dispatcher.subscribe(events.VoiceStateUpdate, hear))
        ending.callback(dispatcher.subscribe(events.VoiceServerUpdate, hear))
        yield


async def _wait_for_answer(
    answers: asyncio.Queue[sessions.VoiceSession],
    gateway: Gateway,
    channel_id: int,
) -> sessions.VoiceSession:
    """Waits until Discord lets the bot in.

    Raises:
        errors.VoiceClosedError: It does not.
    """
    try:
        async with asyncio.timeout(_ANSWER_SECONDS):
            return await answers.get()
    except TimeoutError:
        reason = (
            ", and it never says why. The bot needs the permissions "
            "VIEW_CHANNEL and CONNECT there, the channel must not be full, "
            "and the gateway needs the intent GUILD_VOICE_STATES."
        )
        if isinstance(gateway, _Observable) and not gateway.is_connected:
            reason = (
                ". Right now, the bot or one of its shards has no connection "
                "to Discord, so Discord may not have heard the question. The "
                "connection comes back by itself. Then try again."
            )
        raise errors.VoiceClosedError(
            f"Discord did not let the bot into the channel {channel_id} "
            f"within {_ANSWER_SECONDS:g} seconds{reason}"
        ) from None


async def _connect(
    session: sessions.VoiceSession,
    answers: asyncio.Queue[sessions.VoiceSession],
    ending: contextlib.AsyncExitStack[bool | None],
    seconds: float | None,
    *,
    follow: bool,
) -> client.VoiceClient:
    """Returns the call as soon as the others can hear the bot.

    The first ticket can be older than this `join`, such as after one
    that somebody has cancelled, or after a move. It does not work any
    more, and the right one comes right behind it.

    Args:
        session: The first ticket.
        answers: Where the next ones come in.
        ending: Closes the call.
        seconds: How long to wait for the keys, with each ticket.
        follow: Whether the call can move later.

    Raises:
        errors.VoiceClosedError: The call is over, or it took too long.
    """
    while True:
        async with contextlib.AsyncExitStack() as attempt:
            call = await attempt.enter_async_context(
                client.VoiceClient(session, follow=follow)
            )
            newer = await _wait_for_keys(call, answers, seconds)
            if newer is None:
                await ending.enter_async_context(attempt.pop_all())
                return call
        _log.info(
            "Discord sent a newer ticket for the channel %d, so the bot "
            "joins with that one",
            session.channel_id,
        )
        session = newer


async def _wait_for_keys(
    call: client.VoiceClient,
    answers: asyncio.Queue[sessions.VoiceSession],
    seconds: float | None,
) -> sessions.VoiceSession | None:
    """Waits until the others can hear the bot.

    Returns:
        A newer ticket, if one came first. This call is over then, or it
        will be in a moment.

    Raises:
        errors.VoiceClosedError: The call is over, or it took too long.
    """
    keys = asyncio.create_task(call.wait_until_encrypted())
    newer = asyncio.create_task(answers.get())
    try:
        await asyncio.wait(
            {keys, newer},
            timeout=seconds,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if keys.done() and keys.exception():
            await asyncio.wait({newer}, timeout=_NEWER_SECONDS)
        if newer.done():
            return newer.result()
        if keys.done():
            keys.result()  # This raises why the call is over.
            return None
    finally:
        keys.cancel()
        newer.cancel()
        await asyncio.wait({keys, newer})
    reason = (
        "Phobos sends no sound without it, and Discord does not promise it "
        "for stage channels"
        if call.members
        else "Nobody else was in the channel, so there was nobody to share "
        "the keys with"
    )
    raise errors.VoiceClosedError(
        f"There was no end-to-end encryption within {seconds:g} seconds. "
        f"{reason}."
    )


async def _leave(gateway: Gateway, guild_id: int) -> None:
    """Leaves the channel, wherever the bot is by now."""
    try:
        await gateway.update_voice_state(guild_id, None)
    except errors.PhobosError as error:
        # Without the gateway, Discord ends the call by itself. And this
        # must not hide why the `async with` ended.
        _log.info("Could not say goodbye to the call. %s", error)
