"""The moment from which a bot knows where it is."""

import asyncio
import logging
from typing import Final

from phobos import events
from phobos import listeners
from phobos import models

_log = logging.getLogger(__name__)

_PATIENCE: Final = 10.0
"""The seconds without a new server after which the bot starts."""


class Started(models.Model, events.Event, frozen=True, kw_only=True):
    """The bot is connected and knows its servers.

    It comes once in the life of a bot, also with many shards. `Ready`
    comes for each shard and again after some lost connections, and then
    no server is there yet.

    A server in an outage does not hold it up. A plugin that loads later
    has missed it.

    Example:
        @app.listen
        async def greet(event: bot.Started) -> None:
            print(f"Online in {len(event.guild_ids)} servers")
    """

    guild_ids: tuple[models.Snowflake, ...] = ()
    """The servers that are there. Without the intent `GUILDS`, Discord
    tells about none.
    """


class Arrivals:
    """Watches the servers come in, and says once that all are there."""

    def __init__(
        self,
        dispatcher: listeners.Dispatcher,
        *,
        connections: int,
        hears_servers: bool,
    ) -> None:
        """Starts before Discord has said anything.

        Args:
            dispatcher: Gets `Started`.
            connections: How many the bot has here. Each shard has one.
            hears_servers: Whether Discord sends the servers at all.
        """
        self._dispatcher = dispatcher
        self._connections = connections
        self._hears_servers = hears_servers
        self._missing: dict[tuple[int, int] | None, set[int]] = {}
        """What each shard has announced, but not sent."""

        self._here: dict[models.Snowflake, None] = {}
        self._has_started = False
        self._timeout: asyncio.TimerHandle | None = None

    def look(self, event: events.Event) -> None:
        """Takes every event, after the dispatcher has got it.

        So a handler that remembers servers starts to work on the last
        one before anybody hears `Started`.
        """
        if self._has_started:
            return
        if isinstance(event, events.Ready):
            # A new session announces everything again.
            announced = event.guilds if self._hears_servers else ()
            self._missing[event.shard] = {guild.id for guild in announced}
        elif isinstance(event, events.GuildCreate | events.GuildDelete):
            for missing in self._missing.values():
                missing.discard(event.id)
            if isinstance(event, events.GuildCreate) and not event.unavailable:
                self._here[event.id] = None
            else:
                self._here.pop(event.id, None)
        else:
            return
        self.close()
        if len(self._missing) < self._connections:
            return  # A shard still waits for its turn.
        if any(self._missing.values()):
            loop = asyncio.get_running_loop()
            self._timeout = loop.call_later(_PATIENCE, self._give_up)
        else:
            self._start()

    def close(self) -> None:
        """Stops waiting, because the bot ends."""
        if self._timeout is not None:
            self._timeout.cancel()

    def _give_up(self) -> None:
        """Goes on without the servers that did not come."""
        _log.warning(
            "The bot starts without %d of its servers, because they did "
            "not come",
            sum(map(len, self._missing.values())),
        )
        self._start()

    def _start(self) -> None:
        """Tells everybody, once."""
        self._has_started = True
        self._dispatcher.dispatch(Started(guild_ids=tuple(self._here)))
