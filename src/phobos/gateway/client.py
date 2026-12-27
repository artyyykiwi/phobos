"""The gateway, as one stream of events."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
import logging
import types
from typing import Final, Self

from phobos import errors
from phobos import events
from phobos import intents as intents_lib
from phobos import models
from phobos.gateway import connection
from phobos.gateway import frames
from phobos.gateway import limits
from phobos.gateway import presences as presences_lib
from phobos.gateway import queues
from phobos.gateway import requests
from phobos.gateway import session
from phobos.gateway import sockets

_log = logging.getLogger(__name__)

_MOST_EVENTS: Final = 10_000


class GatewayClient:
    """Stays connected and hands out one event after another.

    A background task reads the connection, so the loop may be slow.
    Only code that blocks the whole program for a long time can miss a
    heartbeat. `break` alone does not disconnect, but leaving the
    `async with` block does.

    Example:
        async with GatewayClient(token, intents=wanted) as client:
            async for event in client:
                ...
    """

    def __init__(
        self,
        token: str | models.Secret,
        *,
        intents: intents_lib.Intents,
        url: str = "wss://gateway.discord.gg",
        compress: bool = True,
        shard: tuple[int, int] | None = None,
        presence: presences_lib.Presence | None = None,
        before_identify: Callable[[], Awaitable[object]] | None = None,
        rest: models.ModelCalls | None = None,
    ) -> None:
        """Prepares the client. Nothing connects before `async with`.

        Args:
            token: The bot's token.
            intents: Which events Discord should send.
            url: Where Discord listens, without a query. Tests use their
                own address.
            compress: Whether Discord packs its data.
            shard: The number of this connection, from 0 on, and how
                many there are.
            presence: What people see of the bot from the start.
            before_identify: Awaited each time before a new session
                starts, so that several clients can take turns. Resuming
                does not call it. It is cancelled if the connection is
                lost meanwhile.
            rest: A `restful.RESTClient`. With it, the objects in the
                events can act, as in `event.respond("Hi")`.

        Raises:
            ValueError: The token, the shard or the URL is impossible.
        """
        # Some tools print the variables of a function that failed.
        token = models.Secret(token) if isinstance(token, str) else token
        if not url.startswith(("ws://", "wss://")) or "?" in url or "#" in url:
            raise ValueError(
                "url must start with wss:// or ws:// and have no ? or #, but "
                f"it is {url!r}. Phobos adds the query itself."
            )
        if shard is not None and not 0 <= shard[0] < shard[1]:
            raise ValueError(
                f"shard is {shard}, but the first number must be at least 0 "
                "and smaller than the second one."
            )
        identify = frames.Identify(
            token=models.Secret.from_token(token),
            intents=intents,
            properties=frames.Properties(),
            shard=shard,
        )
        self.rest = rest
        """What the objects in the events use to act. None if they
        cannot. A change counts from the next connection on.
        """

        self._intents = intents
        self._compress = compress
        self._before_identify = before_identify
        self._session = session.Session(identify, url=url)
        if presence is not None:
            self._session.show(presences_lib.describe(presence))
        self._backoff = limits.Backoff()
        self._inbox = queues.Inbox(_MOST_EVENTS, label=self._session.label)
        self._outbox = queues.Outbox()
        self._task: asyncio.Task[None] | None = None
        self._is_open = False

    @property
    def intents(self) -> intents_lib.Intents:
        """Which events Discord sends."""
        return self._intents

    @property
    def dropped(self) -> int:
        """How many events were lost because the loop was too slow."""
        return self._inbox.dropped

    async def __aenter__(self) -> Self:
        """Starts to connect in the background.

        Raises:
            errors.AlreadyUsedError: The client was used before.
        """
        if self._task is not None:
            raise errors.AlreadyUsedError(
                "GatewayClient works for one `async with` only. Make a new "
                "client for each one."
            )
        self._is_open = True
        self._task = asyncio.create_task(self._run())
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Closes with code 1000, so the bot shows as offline."""
        self._is_open = False
        self._inbox.end(_not_connected())
        if self._task is not None:
            # At the end of a program, asyncio cancels all tasks. Then a
            # second cancel would cut off the goodbye. A timeout that
            # ends now looks the same, but its task goes on. So
            # `_stay_connected` looks at `_is_open` too.
            if not self._task.cancelling():
                self._task.cancel()
            # Awaiting the task itself would mix up two cancels: this
            # one and one that somebody sends to us from outside.
            await asyncio.wait([self._task])

    def __aiter__(self) -> Self:
        """Returns itself, because there is only one stream."""
        return self

    async def __anext__(self) -> events.Event:
        """Waits for the next event.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
        """
        if not self._is_open:
            raise _not_connected()
        return await self._inbox.get()

    async def update_voice_state(
        self,
        guild_id: int,
        channel_id: int | None,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> None:
        """Joins a voice channel, moves to another one or leaves.

        This does not wait for Discord. While there is no connection,
        the request is kept and sent later. The answer comes as events.

        Args:
            guild_id: The server.
            channel_id: The voice channel, or `None` to leave.
            self_mute: Whether the bot shows that it does not speak.
            self_deaf: Whether the bot shows that it does not listen.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
        """
        channel = None if channel_id is None else models.Snowflake(channel_id)
        self._ask(
            frames.UpdateVoiceState(
                guild_id=models.Snowflake(guild_id),
                channel_id=channel,
                self_mute=self_mute,
                self_deaf=self_deaf,
            )
        )

    async def update_presence(self, presence: presences_lib.Presence) -> None:
        """Changes what people see of the bot.

        It stays that way, also after a lost connection. Discord allows
        5 changes in 20 seconds.

        Args:
            presence: The new status and activity. An empty `Presence()`
                shows only that the bot is online.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
        """
        command = presences_lib.describe(presence)
        self._ask(command, topic=command.opcode)
        self._session.show(command)

    async def request_guild_members(
        self,
        guild_id: int,
        *,
        query: str | None = None,
        limit: int | None = None,
        user_ids: Iterable[int] | None = None,
        presences: bool = False,
        nonce: str | None = None,
    ) -> None:
        """Asks for people in a server. Without a choice, for everyone.

        This does not wait for the answer. It comes as one or more
        `events.GuildMembersChunk`, and the last one has `is_last`. If
        the connection is lost, it may never come. So wait for it only
        with a time limit.

        Discord allows to ask for everyone in a server once in 30
        seconds. If it is too early, `events.RateLimited` comes.

        Args:
            guild_id: The server.
            query: How the user name begins.
            limit: How many people `query` may find. None means 100, and
                more are not possible.
            user_ids: The people, instead of `query`. Up to 100.
            presences: Whether to send what they do, too. This needs the
                intent `GUILD_PRESENCES`.
            nonce: Up to 32 bytes that come back with every part of the
                answer, to tell several requests apart.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
            errors.PayloadTooLargeError: `query` is far too long.
            ValueError: A choice is impossible, or an intent is missing.
                Asking for everyone needs `GUILD_MEMBERS`.
        """
        self._ask(
            requests.ask_for_members(
                guild_id,
                query=query,
                limit=limit,
                user_ids=user_ids,
                presences=presences,
                nonce=nonce,
                intents=self._intents,
            )
        )

    async def request_soundboard_sounds(
        self, guild_ids: Iterable[int]
    ) -> None:
        """Asks for the sounds that some servers have uploaded.

        This does not wait for the answer. It comes as one
        `events.SoundboardSounds` for each server.

        Args:
            guild_ids: The servers. About 180 fit into one request.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
            errors.PayloadTooLargeError: There are too many servers.
        """
        chosen = tuple(models.Snowflake(guild_id) for guild_id in guild_ids)
        if chosen:
            self._ask(frames.RequestSoundboardSounds(guild_ids=chosen))

    async def request_channel_info(self, guild_id: int) -> None:
        """Asks for the texts and the calls in all voice channels.

        This does not wait for the answer. It comes as one
        `events.ChannelInfo`.

        Args:
            guild_id: The server.

        Raises:
            errors.GatewayClosedError: Discord refused for good.
            errors.NotConnectedError: There is no `async with` around.
        """
        self._ask(
            frames.RequestChannelInfo(
                guild_id=models.Snowflake(guild_id),
                fields=("status", "voice_start_time"),
            )
        )

    def _ask(
        self, command: frames.Command, *, topic: int | None = None
    ) -> None:
        """Sends a command as soon as Discord listens.

        What is wrong with the command comes up first. A sharded gateway
        needs that for a shard that is not open yet.
        """
        raw = frames.encode(command)
        if not self._is_open:
            raise _not_connected()
        self._outbox.put(raw, topic=topic)

    async def _run(self) -> None:
        """Hands an error that ends everything to the user's code."""
        label = self._session.label
        level = self._session.choose_level(logging.INFO)
        _log.log(level, "%sConnecting to Discord", label)
        try:
            await self._stay_connected()
        except Exception as error:
            level = self._session.choose_level(logging.ERROR)
            # Only our own errors explain themselves.
            if isinstance(error, errors.PhobosError):
                _log.log(level, "%sThe gateway stopped. %s", label, error)
            else:
                _log.log(level, "%sThe gateway stopped", label, exc_info=True)
            self._inbox.end(error)
            self._outbox.end(error)

    async def _stay_connected(self) -> None:
        """Connects again and again. This is the only such loop."""
        while True:
            lost = await self._connect_once()
            if not self._is_open:
                return
            what = (
                "Lost the connection"
                if self._session.is_accepted
                else "Could not connect to Discord"
            )
            self._session.lose(lost.code)
            wait = max(self._backoff.after(lost.lived), lost.pause)
            _log.log(
                # One loss after a long time is normal on Discord.
                logging.WARNING if wait else logging.INFO,
                "%s%s. %s Connecting again %s",
                self._session.label,
                what,
                lost,
                f"in {wait:.1f} seconds" if wait else "now",
            )
            await asyncio.sleep(wait)

    async def _connect_once(self) -> sockets.LostError:
        """Uses one connection until it is lost, and returns why."""
        try:
            async with sockets.connect(
                self._session.url, compress=self._compress
            ) as socket:
                return await connection.Connection(
                    socket,
                    self._session,
                    inbox=self._inbox,
                    outbox=self._outbox,
                    before_identify=self._before_identify,
                    rest=self.rest,
                ).run()
        except sockets.LostError as lost:
            return lost


def _not_connected() -> errors.NotConnectedError:
    """Explains how to use the client."""
    return errors.NotConnectedError(
        "GatewayClient is not connected. Use it inside "
        "`async with GatewayClient(...) as client:`."
    )
