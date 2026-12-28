"""What a bot can do where people write messages."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable, Sequence
import contextlib
import datetime
from typing import TYPE_CHECKING, Unpack

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import cleaning
from phobos.models.channels import typing_signs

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
        message: str | drafts.Draft = "",
        *,
        reply_to: messages_lib.Message | int | None = None,
        stickers: Sequence[stickers_lib.StickerItem | int] = (),
        tts: bool = False,
        **parts: Unpack[drafts.MessageParts],
    ) -> messages_lib.Message:
        """Sends text, embeds, files, a poll, a layout or stickers.

        The bot needs the permission SEND_MESSAGES, or in a thread
        SEND_MESSAGES_IN_THREADS.

        Example:
            await channel.send("The map", files=[file], silent=True)

        Args:
            message: Text, a `layouts.Embed` or a `layouts.Message`.
            reply_to: A message in this channel, or its ID. Then this is
                a reply, but its author gets no ping. If that message is
                gone, this one arrives without it. The bot needs the
                permission READ_MESSAGE_HISTORY for a reply.
            stickers: Up to three stickers of the server, or their IDs.
                The text may be empty then. A layout cannot have any.
            tts: Whether Discord reads the text out loud to everyone who
                has the channel open. The bot needs the permission
                SEND_TTS_MESSAGES.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`.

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
            **parts,
        )

    async def show_typing(self) -> None:
        """Shows for ten seconds that the bot is typing.

        For work that takes longer, use `typing`.
        """
        await self._client.show_typing(self.id)

    def typing(self) -> contextlib.AbstractAsyncContextManager[None]:
        """Shows that the bot is typing, as long as the work takes.

            async with channel.typing():
                answer = await think(question)
            await channel.send(answer)

        Send the answer after the block. Discord ends the sign when a
        message comes, and inside the block it would start again. If the
        sign cannot be shown, the log says so and the work goes on.
        """
        return typing_signs.show(self._client, self.id)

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
        """Deletes messages of this channel for good, however many.

        Two or more must be younger than two weeks. If one is older,
        Discord deletes none of them. `message.delete()` works for old
        ones too, one by one. What is gone already does no harm.

        The bot needs the permission MANAGE_MESSAGES.

        Args:
            messages: The messages, or their IDs.
            reason: The text for the server's audit log. If there is
                only one message, Discord does not take it.
        """
        ids = [unique.find_id(message) for message in messages]
        await cleaning.delete(self._client, self.id, ids, reason=reason)

    async def purge(
        self,
        most: int,
        *,
        check: Callable[[messages_lib.Message], bool] | None = None,
        before: messages_lib.Message | int | datetime.datetime | None = None,
        after: messages_lib.Message | int | datetime.datetime | None = None,
        reason: str | None = None,
    ) -> list[messages_lib.Message]:
        """Cleans up this channel, and returns what it has deleted.

            gone = await channel.purge(
                100, check=lambda message: message.author == spammer
            )

        It reads everything first and then deletes, so an error in
        `check` deletes nothing. Nobody can bring the messages back.

        These stay, whatever `check` says: pinned messages, those that
        are older than two weeks, and those that nobody can delete, such
        as the first one in a thread. To delete a pinned message, use
        `message.delete()`.

        Without the Message Content intent, `check` sees no text of
        other people. The bot needs the permissions VIEW_CHANNEL,
        READ_MESSAGE_HISTORY and MANAGE_MESSAGES.

        Args:
            most: How many messages to look at, the newest first. Of
                these, it deletes those that `check` wants.
            check: Whether to delete a message. Without it, all of them.
            before: Only messages that are older than this one, its ID
                or a time.
            after: Only messages that are newer than this one, its ID or
                a time. Then it begins with the oldest.
            reason: The text for the server's audit log. If there is
                only one message, Discord does not take it.

        Raises:
            ValueError: `most` is no number of messages, `check` is an
                `async` function, or a time has no time zone.
        """
        cleaning.check_number(most)
        border = cleaning.find_border()
        messages = self._client.history(
            self.id,
            before=_find_end(before),
            after=None if after is None else cleaning.later(after, border),
            most=most,
        )
        found = await cleaning.collect(messages, check, border)
        await cleaning.delete(
            self._client,
            self.id,
            [message.id for message in found],
            reason=reason,
        )
        return found


def _find_end(
    point: messages_lib.Message | int | datetime.datetime | None,
) -> int | datetime.datetime | None:
    """Returns the ID of a message. A time stays as it is."""
    return point.id if isinstance(point, unique.Unique) else point
