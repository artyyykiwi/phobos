"""What a bot can do where people write messages."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from typing import TYPE_CHECKING

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos.models.messages import messages as messages_lib
    from phobos.models.messages import pins
    from phobos.models.sending import drafts


class MessagePlaceActions(connected.Connected):
    """The methods of a channel about its messages."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def send(
        self,
        message: str | drafts.Draft,
        *,
        reply_to: messages_lib.Message | int | None = None,
    ) -> messages_lib.Message:
        """Sends text, embeds, files, a poll or a layout.

        The bot needs the permission SEND_MESSAGES, or in a thread
        SEND_MESSAGES_IN_THREADS.

        Args:
            message: Text or a `layouts.Message`.
            reply_to: A message in this channel, or its ID. Then this is
                a reply, but its author gets no ping. If that message is
                gone, this one arrives without it. The bot needs the
                permission READ_MESSAGE_HISTORY for a reply.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        number = None if reply_to is None else unique.find_id(reply_to)
        return await self._client.send(self.id, message, reply_to=number)

    async def show_typing(self) -> None:
        """Shows for ten seconds that the bot is typing."""
        await self._client.show_typing(self.id)

    def history(
        self, *, most: int | None = None
    ) -> AsyncGenerator[messages_lib.Message]:
        """Reads old messages, from the newest to the oldest.

        It asks for the next page only when your loop gets there.

        Args:
            most: How many messages to read. Without it, all of them.
        """
        return self._client.history(self.id, most=most)

    async def fetch_message(self, message_id: int) -> messages_lib.Message:
        """Returns one message of this channel.

        Without the Message Content Intent, the text of other people is
        empty. In the chat of a call, the bot needs CONNECT too.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.

        Args:
            message_id: The ID of the message.
        """
        return await self._client.get_channel_message(self.id, message_id)

    def fetch_pins(
        self, *, most: int | None = None
    ) -> AsyncGenerator[pins.MessagePin]:
        """Reads everything that is pinned to this channel.

        The newest pin comes first. Without the permission
        READ_MESSAGE_HISTORY, there is nothing.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.

        Args:
            most: How many to read. Without it, all of them.
        """
        return self._client.channel_pins(self.id, most=most)

    async def delete_messages(
        self,
        messages: Sequence[messages_lib.Message | int],
        *,
        reason: str | None = None,
    ) -> None:
        """Deletes many messages of this channel at once, for good.

        They must be younger than two weeks. If one is older or comes
        twice, Discord deletes nothing.

        The bot needs the permission MANAGE_MESSAGES.

        Args:
            messages: The messages, or their IDs. From 2 to 100.
            reason: The text for the server's audit log.
        """
        await self._client.bulk_delete_messages(
            self.id, messages=unique.find_ids(messages), reason=reason
        )
