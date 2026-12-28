"""Many connections, as one stream of events."""

import asyncio
import collections
from collections.abc import Awaitable, Callable, Iterable
import functools
import logging
import math
import statistics
import types
from typing import Never, Self

from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents as intents_lib
from phobos import models
from phobos.sharding import streams
from phobos.sharding import turns

_log = logging.getLogger(__name__)


class ShardedGateway:
    """Does what `GatewayClient` does, with several connections.

    Discord splits the servers of the bot between them. Each shard sends
    its own `Ready`. Direct messages come only from shard 0.

    Example:
        many = ShardedGateway(token, intents=wanted, count=4)
        async with many:
            async for event in many:
                ...
    """

    def __init__(
        self,
        token: str | models.Secret,
        *,
        intents: intents_lib.Intents,
        count: int,
        numbers: Iterable[int] | None = None,
        max_concurrency: int = 1,
        url: str = "wss://gateway.discord.gg",
        compress: bool = True,
        presence: gateway.Presence | None = None,
        rest: models.ModelCalls | None = None,
    ) -> None:
        """Prepares the shards. Nothing connects before `async with`.

        Discord recommends a `count` and allows a `max_concurrency` for
        each bot. Both are in the answer to `GET /gateway/bot`.

        Args:
            token: The bot's token.
            intents: Which events Discord should send.
            count: How many shards the whole bot has.
            numbers: Which of them run here, from 0 on. Without it, all
                of them do.
            max_concurrency: How many shards may start at once.
            url: Where Discord listens, without a query. Tests use their
                own address.
            compress: Whether Discord packs its data.
            presence: What people see of the bot from the start.
            rest: A `restful.RESTClient`. With it, the objects in the
                events can act, as in `event.respond("Hi")`.

        Raises:
            ValueError: The token, the intents, a number or the URL is
                impossible.
        """
        # Some tools print the variables of a function that failed.
        if not isinstance(token, models.Secret):
            token = models.Secret(token)
        if count < 1 or max_concurrency < 1:
            raise ValueError(
                "count and max_concurrency must be at least 1, but they are "
                f"{count} and {max_concurrency}."
            )
        chosen = sorted(set(range(count) if numbers is None else numbers))
        if not chosen or chosen[0] < 0 or chosen[-1] >= count:
            raise ValueError(
                f"numbers must have at least one shard, and all from 0 to "
                f"{count - 1}, but it is {chosen}."
            )
        self._intents = intents
        self._rest = rest
        self._turns = turns.Turns(chosen, most=max_concurrency)
        self._count = count
        self._shards = {
            number: gateway.GatewayClient(
                token,
                intents=intents,
                url=url,
                compress=compress,
                shard=(number, count),
                presence=presence,
                before_identify=functools.partial(self._turns.take, number),
                rest=rest,
            )
            for number in chosen
        }
        # What people ask of a shard before it starts.
        self._early: dict[int, list[Callable[[], Awaitable[None]]]] = {
            number: [] for number in chosen
        }
        self._stream = streams.Stream()
        self._tasks: list[asyncio.Task[None]] = []
        self._is_open = False

    @property
    def intents(self) -> intents_lib.Intents:
        """Which events Discord sends."""
        return self._intents

    @property
    def numbers(self) -> tuple[int, ...]:
        """Which shards run here."""
        return tuple(self._shards)

    @property
    def rest(self) -> models.ModelCalls | None:
        """What the objects in the events use to act.

        None if they cannot. A change counts from the next connections
        on.
        """
        return self._rest

    @rest.setter
    def rest(self, rest: models.ModelCalls | None) -> None:
        self._rest = rest
        for shard in self._shards.values():
            shard.rest = rest

    @property
    def is_connected(self) -> bool:
        """Whether Discord listens to all shards that run here."""
        if "is_connected" in vars(self):
            own: bool = vars(self)["is_connected"]
            return own
        return all(shard.is_connected for shard in self._shards.values())

    @is_connected.setter
    def is_connected(self, value: Never) -> None:
        self._keep_own("is_connected", value)

    @property
    def latency(self) -> float:
        """The seconds that Discord took to answer the last heartbeats.

        This is the average of all shards that know it, and `math.nan`
        while none of them does. See `GatewayClient.latency`.
        """
        if "latency" in vars(self):
            own: float = vars(self)["latency"]
            return own
        known = [
            shard.latency
            for shard in self._shards.values()
            if not math.isnan(shard.latency)
        ]
        return statistics.fmean(known) if known else math.nan

    @latency.setter
    def latency(self, value: Never) -> None:
        self._keep_own("latency", value)

    def _keep_own(self, name: str, value: object) -> None:
        """Lets a subclass from before 0.0.4 have its own attribute.

        Raises:
            AttributeError: This is no subclass, so somebody wants to
                change what only Phobos knows.
        """
        if type(self) is ShardedGateway:
            raise AttributeError(
                f"{name} only tells you something, so it cannot change."
            )
        vars(self)[name] = value

    @property
    def dropped(self) -> int:
        """How many events were lost because the loop was too slow."""
        return sum(shard.dropped for shard in self._shards.values())

    def find_shard(self, guild_id: int) -> gateway.GatewayClient:
        """Returns the connection that has a server.

        `is_connected` and `latency` are then those of this one shard.
        Do not open it and do not read its events, because this object
        does both.

        Raises:
            ValueError: The shard of that server does not run here.
        """
        return self._shards[self._find_number(guild_id)]

    async def __aenter__(self) -> Self:
        """Starts to connect in the background.

        Raises:
            errors.AlreadyUsedError: It was used before.
        """
        if self._tasks:
            raise errors.AlreadyUsedError(
                "ShardedGateway works for one `async with` only. Make a new "
                "one each time."
            )
        self._is_open = True
        count = len(self._shards)
        _log.info(
            "Connecting to Discord with %d %s",
            count,
            "shard" if count == 1 else "shards",
        )
        self._tasks = [
            asyncio.create_task(self._follow(number))
            for number in self._shards
        ]
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Closes every shard with code 1000, all at the same time."""
        self._is_open = False
        self._stop(_not_connected())
        await asyncio.wait(self._tasks)

    def __aiter__(self) -> Self:
        """Returns itself, because there is only one stream."""
        return self

    async def __anext__(self) -> events.Event:
        """Waits for the next event of any shard.

        Raises:
            errors.GatewayClosedError: Discord refused a shard for good.
                Then all of them are closed, and events that still wait
                in the others are lost.
            errors.NotConnectedError: There is no `async with` around.
        """
        if not self._is_open:
            raise _not_connected()
        return await self._stream.get()

    async def update_voice_state(
        self,
        guild_id: int,
        channel_id: int | None,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> None:
        """Joins a voice channel, moves to another one or leaves.

        This does not wait for Discord. While the shard of that server
        has no connection, the request is kept and sent later. The
        answer comes as events.

        Args:
            guild_id: The server.
            channel_id: The voice channel, or `None` to leave.
            self_mute: Whether the bot shows that it does not speak.
            self_deaf: Whether the bot shows that it does not listen.

        Raises:
            errors.GatewayClosedError: Discord refused a shard for good.
            errors.NotConnectedError: There is no `async with` around.
            ValueError: The shard of that server does not run here.
        """
        number = self._find_number(guild_id)
        await self._ask(
            number,
            functools.partial(
                self._shards[number].update_voice_state,
                guild_id,
                channel_id,
                self_mute=self_mute,
                self_deaf=self_deaf,
            ),
        )

    async def update_presence(self, presence: gateway.Presence) -> None:
        """Changes what people see of the bot, on every shard.

        It works as `GatewayClient.update_presence` does, and raises the
        same errors.
        """
        for number, shard in self._shards.items():
            await self._ask(
                number, functools.partial(shard.update_presence, presence)
            )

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

        It works as `GatewayClient.request_guild_members` does, and
        raises the same errors. It is a `ValueError` too if the shard of
        that server does not run here.
        """
        number = self._find_number(guild_id)
        await self._ask(
            number,
            functools.partial(
                self._shards[number].request_guild_members,
                guild_id,
                query=query,
                limit=limit,
                # A request may wait and be read twice, so no iterator.
                user_ids=None if user_ids is None else tuple(user_ids),
                presences=presences,
                nonce=nonce,
            ),
        )

    async def request_soundboard_sounds(
        self, guild_ids: Iterable[int]
    ) -> None:
        """Asks for the sounds that some servers have uploaded.

        It works as `GatewayClient.request_soundboard_sounds` does, and
        raises the same errors. It is a `ValueError` if the shard of one
        of the servers does not run here. Then nothing is sent.
        """
        by_shard = collections.defaultdict[int, list[int]](list)
        for guild_id in guild_ids:
            by_shard[self._find_number(guild_id)].append(guild_id)
        for number, chosen in by_shard.items():
            request = self._shards[number].request_soundboard_sounds
            await self._ask(number, functools.partial(request, chosen))

    async def request_channel_info(self, guild_id: int) -> None:
        """Asks for the texts and the calls in all voice channels.

        It works as `GatewayClient.request_channel_info` does, and
        raises the same errors. It is a `ValueError` if the shard of
        that server does not run here.
        """
        number = self._find_number(guild_id)
        request = self._shards[number].request_channel_info
        await self._ask(number, functools.partial(request, guild_id))

    def _find_number(self, guild_id: int) -> int:
        """Returns the number of the shard that has a server.

        Raises:
            ValueError: That shard does not run here.
        """
        number = (guild_id >> 22) % self._count  # Discord's own rule.
        if number not in self._shards:
            raise ValueError(
                f"The server {guild_id} belongs to shard {number}, but only "
                f"{list(self._shards)} run here. Look at `numbers`."
            )
        return number

    async def _ask(
        self, number: int, request: Callable[[], Awaitable[None]]
    ) -> None:
        """Asks one shard now, or as soon as it starts.

        Raises:
            errors.GatewayClosedError: Discord refused a shard for good.
            errors.NotConnectedError: There is no `async with` around.
        """
        if not self._is_open:
            raise _not_connected()
        if self._stream.error is not None:
            raise self._stream.error
        try:
            # A wrong argument raises here, also if the shard is not
            # open yet. Later, it would end all of them.
            await request()
        except errors.NotConnectedError:
            if number not in self._early:
                raise
            self._early[number].append(request)

    async def _follow(self, number: int) -> None:
        """Runs one shard. If it is refused, all of them end."""
        try:
            await self._turns.wait_for_group(number)
            async with self._shards[number] as shard:
                for request in self._early.pop(number):
                    await request()
                async for event in shard:
                    await self._stream.put(event)
                    del event  # Or a quiet shard would hold it for long.
        except Exception as error:
            _log.error(
                "Shard %d of %d has ended, so the others close too. %s",
                number,
                self._count,
                error,
            )
            self._stop(error)

    def _stop(self, error: Exception) -> None:
        """Ends the stream, and tells every shard to say goodbye."""
        self._stream.end(error)
        for task in self._tasks:
            # At the end of a program, asyncio cancels all tasks. Then a
            # second cancel would cut off the goodbye. `_follow` has no
            # timeout of its own, which would look the same.
            if not task.cancelling():
                task.cancel()


def _not_connected() -> errors.NotConnectedError:
    """Explains how to use it."""
    return errors.NotConnectedError(
        "ShardedGateway is not connected. Use it inside "
        "`async with ShardedGateway(...) as many:`."
    )
