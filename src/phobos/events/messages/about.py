"""Events about a message that is not in them."""

from phobos import models
from phobos.events import base


class AboutMessage(base.Event, models.Connected):
    """The base of events that only have the IDs of a message."""

    __slots__ = ()

    channel_id: models.Snowflake
    message_id: models.Snowflake

    async def fetch_message(self) -> models.Message:
        """Asks Discord for the message that this is about.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.
        """
        return await self._client.get_channel_message(
            self.channel_id, self.message_id
        )

    async def fetch_channel(self) -> models.Channel:
        """Returns the channel or the thread of the message."""
        return await self._client.get_channel(self.channel_id)
