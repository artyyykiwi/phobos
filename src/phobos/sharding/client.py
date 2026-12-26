"""Many connections, as one stream of events."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
import functools
import logging
import types
from typing import Self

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

        Raises:
            ValueError: The token, a number or the URL is impossible.
        """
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
        self._turns = turns.Turns(chosen, most=max_concurrency)
        self._count = count
        self._shards = {
            number: gateway.GatewayClient(
                token,
                intents=intents,
                url=url,
                compress=compress,
                shard=(number, count),
                before_identify=functools.partial(self._turns.take, number),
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
    def dropped(self) -> int:
        """How many events were lost because the loop was too slow."""
        return sum(shard.dropped for shard in self._shards.values())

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
        if not self._is_open:
            raise _not_connected()
        if self._stream.error is not None:
            raise self._stream.error
        number = (guild_id >> 22) % self._count  # Discord's own rule.
        if number not in self._shards:
            raise ValueError(
                f"The server {guild_id} belongs to shard {number}, but only "
                f"{list(self._shards)} run here. Look at `numbers`."
            )
        request = functools.partial(
            self._shards[number].update_voice_state,
            guild_id,
            channel_id,
            self_mute=self_mute,
            self_deaf=self_deaf,
        )
        if number in self._early:
            self._early[number].append(request)
        else:
            await request()

    async def _follow(self, number: int) -> None:
        """Runs one shard. If it is refused, all of them end."""
        try:
            await self._turns.wait_for_group(number)
            async with self._shards[number] as shard:
                for request in self._early.pop(number):
                    await request()
                async for event in shard:
                    await self._stream.put(event)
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
