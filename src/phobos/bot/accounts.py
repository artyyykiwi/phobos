"""Which account the bot has."""

import logging

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models

_log = logging.getLogger(__name__)


class Account(listeners.NamedListener):
    """Remembers the bot's own user, and follows its changes."""

    def __init__(self, *, connections: int) -> None:
        """Starts before Discord has said who the bot is.

        Args:
            connections: How many the bot has here. Each shard has one.
        """
        self._connections = connections
        self._user: models.User | None = None
        self._servers: dict[tuple[int, int] | None, int] = {}
        """How many servers came at first with each connection."""

    @property
    def user(self) -> models.User:
        """The bot's own user.

        Raises:
            errors.NotConnectedError: Discord has not said it yet.
        """
        if self._user is None:
            raise errors.NotConnectedError(
                "The bot does not know its own account yet, because Discord "
                "sends it after connecting. Use `me` and `join_call` in a "
                "handler or a command."
            )
        return self._user

    async def on_ready(self, event: events.Ready) -> None:
        """Learns the account. Each new session sends it again."""
        self._user = event.user
        if event.shard in self._servers:
            return  # The gateway says itself that it is back.
        self._servers[event.shard] = len(event.guilds)
        if len(self._servers) < self._connections:
            return  # The last shard speaks for all of them.
        count = sum(self._servers.values())
        shards = self._connections
        _log.info(
            "Online as %s in %d %s%s",
            event.user.username,
            count,
            "server" if count == 1 else "servers",
            f" on {shards} shards" if shards > 1 else "",
        )

    async def on_user_update(self, event: events.UserUpdate) -> None:
        """Learns a new name or picture."""
        # Two objects are equal only if one has the class of the other.
        # So the event itself would equal no user in a message.
        self._user = models.copy_as(models.User, event)
