"""Which account the bot has."""

import msgspec

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models


class Account(listeners.NamedListener):
    """Remembers the bot's own user, and follows its changes."""

    def __init__(self) -> None:
        """Starts before Discord has said who the bot is."""
        self._user: models.User | None = None

    @property
    def user(self) -> models.User:
        """The bot's own user.

        Raises:
            errors.NotConnectedError: Discord has not said it yet.
        """
        if self._user is None:
            raise errors.NotConnectedError(
                "The bot does not know its own account yet, because Discord "
                "sends it after connecting. Use `me` in a handler or a "
                "command."
            )
        return self._user

    async def on_ready(self, event: events.Ready) -> None:
        """Learns the account. Each new session sends it again."""
        self._user = event.user

    async def on_user_update(self, event: events.UserUpdate) -> None:
        """Learns a new name or picture."""
        # Two objects are equal only if one has the class of the other.
        # So the event itself would equal no user in a message.
        self._user = models.User(**msgspec.structs.asdict(event))
