"""What a bot can do where people write messages."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import TYPE_CHECKING

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos.models.expressions import stickers as stickers_lib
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
        stickers: Sequence[stickers_lib.StickerItem | int] = (),
        tts: bool = False,
    ) -> messages_lib.Message:
        """Sends text, embeds, files, a poll, a layout or stickers.

        The bot needs the permission SEND_MESSAGES, or in a thread
        SEND_MESSAGES_IN_THREADS.

        Args:
            message: Text or a `layouts.Message`.
            reply_to: A message in this channel, or its ID. Then this is
                a reply, but its author gets no ping. If that message is
                gone, this one arrives without it. The bot needs the
                permission READ_MESSAGE_HISTORY for a reply.
            stickers: Up to three stickers of the server, or their IDs.
                The text may be empty then. A layout cannot have any.
            tts: Whether Discord reads the text out loud to everyone who
                has the channel open. The bot needs the permission
                SEND_TTS_MESSAGES.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        number = None if reply_to is None else unique.find_id(reply_to)
        return await self._client.send(
            self.id,
            message,
            reply_to=number,
            stickers=unique.find_ids(stickers),
            tts=tts,
        )

    async def show_typing(self) -> None:
        """Shows for ten seconds that the bot is typing."""
        await self._client.show_typing(self.id)

    def history(
        self,
        *,
        before: messages_lib.Message | int | datetime.datetime | None = None,
        after: messages_lib.Message | int | datetime.datetime | None = None,
        most: int | None = None,
    ) -> AsyncGenerator[messages_lib.Message]:
        """Reads old messages, from the newest to the oldest.

        With `after`, it reads from the oldest to the newest instead,
        also when `before` is there too. It asks for the next page only
        when your loop gets there.

        Args:
            before: Only messages that are older than this one, its ID
                or a time.
            after: Only messages that are newer than this one or its ID.
                With a time, the messages of that moment come too.
            most: How many messages to read. Without it, all of them.

        Raises:
            ValueError: A time has no time zone.
        """
        return self._client.history(
            self.id,
            before=_find_end(before),
            after=_find_end(after),
            most=most,
        )

    async def fetch_messages_around(
        self, message: messages_lib.Message | int, *, most: int = 50
    ) -> list[messages_lib.Message]:
        """Returns a message and its neighbours, the newest first.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.

        Args:
            message: The message in the middle, or its ID. If it is
                gone, its neighbours come without it.
            most: How many messages to return, up to 100.

        Raises:
            ValueError: `most` is not from 1 to 100.
        """
        return await self._client.messages_around(
            self.id, unique.find_id(message), most=most
        )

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


def _find_end(
    point: messages_lib.Message | int | datetime.datetime | None,
) -> int | datetime.datetime | None:
    """Returns the ID of a message. A time stays as it is."""
    return point.id if isinstance(point, unique.Unique) else point
