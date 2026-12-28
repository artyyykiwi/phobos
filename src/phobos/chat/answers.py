"""Sends the answers to one chat message, each to the right place."""

import asyncio
import logging
from typing import Final, Protocol, override

import msgspec

from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib

_log = logging.getLogger(__name__)

_NO_HISTORY: Final = 160002
"""Discord's code when the bot may not read what it replies to."""

_CLOSED: Final = 50007
"""Discord's code for a person who accepts no direct messages."""

_SORRY: Final = (
    "This answer is only for you, but I cannot send you a direct message."
)


class ChatCalls(Protocol):
    """The calls that read and answer a chat message.

    `RESTClient` has them. Any other object with them works too.
    """

    async def send(
        self,
        channel_id: int,
        message: layouts.Message,
        *,
        reply_to: int | None = None,
    ) -> models.Message:
        """Sends a message. It may be a reply to another one."""
        ...

    async def edit_message(
        self, channel_id: int, message_id: int, message: layouts.Message
    ) -> object:
        """Changes a message of the bot."""
        ...

    async def show_typing(self, channel_id: int) -> object:
        """Shows for some seconds that the bot is typing."""
        ...

    async def open_direct_message(self, user_id: int) -> models.Channel:
        """Returns the channel for direct messages with a person."""
        ...

    async def get_channel(self, channel_id: int) -> models.Channel:
        """Returns a channel or a thread, with the ID of its server."""
        ...

    async def get_user(self, user_id: int) -> models.User:
        """Returns a person. Only `commands.whole_user` needs it."""
        ...

    async def get_guild_role(self, guild_id: int, role_id: int) -> models.Role:
        """Returns a role. Only `commands.whole_role` needs it."""
        ...

    async def fetch_permissions(
        self, channel_id: int, user_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a member of a server may do in a channel."""
        ...


class Answers:
    """All answers to one chat message, one after the other.

    The lock keeps them in order.
    """

    def __init__(self, event: events.MessageCreate, rest: ChatCalls) -> None:
        """Prepares everything, but sends nothing."""
        self._event = event
        self._rest = rest
        self._lock = asyncio.Lock()
        self._first: ChatAnswer | None = None
        """What `change` changes."""

        self._is_first_private = False
        """Whether the first answer was private, even if it is lost."""

    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> interactions.Answer:
        """Sends one more message."""
        async with self._lock:
            return await self._send(message, private=private)

    async def change(self, message: layouts.Message, *, private: bool) -> None:
        """Changes the first answer, or gives it.

        Args:
            message: How it looks from now on.
            private: Who sees it, if there is nothing to change yet.
        """
        async with self._lock:
            if self._first is None:
                await self._send(
                    message, private=private or self._is_first_private
                )
            else:
                await self._change(self._first, message)

    async def delete(self) -> None:
        """Deletes the first answer.

        Raises:
            errors.CommandError: There is no answer yet.
        """
        async with self._lock:
            if self._first is None:
                raise errors.CommandError(
                    "There is no first answer that context.delete() could "
                    "delete. Call context.respond(...) first, or delete what "
                    "it returned."
                )
            await self._delete(self._first)

    async def change_one(
        self, answer: "ChatAnswer", message: layouts.Message
    ) -> None:
        """Changes one answer, or tries again to deliver it."""
        async with self._lock:
            await self._change(answer, message)

    async def delete_one(self, answer: "ChatAnswer") -> None:
        """Deletes one answer. If it is lost, there is nothing to do."""
        async with self._lock:
            await self._delete(answer)

    async def _send(
        self, message: layouts.Message, *, private: bool
    ) -> "ChatAnswer":
        """Sends a message, and remembers the first one."""
        if self._first is None:
            # After an error, `change` must not show it to everybody.
            self._is_first_private |= private
        answer = ChatAnswer(self, is_private=private)
        await self._deliver(answer, message)
        if self._first is None and private is self._is_first_private:
            self._first = answer
        return answer

    async def _change(
        self, answer: "ChatAnswer", message: layouts.Message
    ) -> None:
        if answer.message is None:
            # The person knows only the reply that says so. That one is
            # public, so nothing may lead to it.
            await self._deliver(answer, message)
            return
        await self._rest.edit_message(
            answer.message.channel_id,
            answer.message.id,
            self._spare_others(message),
        )

    async def _delete(self, answer: "ChatAnswer") -> None:
        if answer.message is not None:
            await answer.message.delete()
        if answer is self._first:
            self._first = None

    async def _deliver(
        self, answer: "ChatAnswer", message: layouts.Message
    ) -> None:
        """Sends an answer to its place, if the person lets the bot."""
        message = self._spare_others(message)
        if answer.is_private and self._event.guild_id is not None:
            answer.message = await self._send_directly(message)
        else:
            answer.message = await self._reply(message)

    async def _reply(self, message: layouts.Message) -> models.Message:
        """Sends a message that the whole channel sees."""
        channel_id = self._event.channel_id
        try:
            return await self._rest.send(
                channel_id, message, reply_to=self._event.id
            )
        except errors.HTTPError as error:
            if error.code != _NO_HISTORY:
                raise
        return await self._rest.send(channel_id, message)

    async def _send_directly(
        self, message: layouts.Message
    ) -> models.Message | None:
        """Sends a message that only the person sees, or none at all."""
        try:
            channel = await self._rest.open_direct_message(
                self._event.author.id
            )
            return await self._rest.send(channel.id, message)
        except errors.ForbiddenError as error:
            if error.code != _CLOSED:  # Then it is not up to the person.
                _log.warning("Phobos could not answer in private. %s", error)
            await self._reply(layouts.Message(content=_SORRY))
            return None

    def _spare_others(self, message: layouts.Message) -> layouts.Message:
        """Takes away the pings that nobody asked for by name."""
        if message.mentions.users is not True:
            return message
        mentions = msgspec.structs.replace(
            message.mentions, users=(self._event.author.id,)
        )
        return msgspec.structs.replace(message, mentions=mentions)


class ChatAnswer(interactions.Answer):
    """A reply in the channel, or a direct message to the person."""

    def __init__(self, answers: Answers, *, is_private: bool) -> None:
        """Starts without a message, because it is not sent yet."""
        self._answers = answers
        self.is_private = is_private
        self.message: models.Message | None = None
        """None if the person accepts no direct messages."""

    @override
    async def change(self, message: layouts.Message) -> None:
        await self._answers.change_one(self, message)

    @override
    async def delete(self) -> None:
        await self._answers.delete_one(self)

    @override
    async def fetch_message(self) -> models.Message:
        if self.message is None:
            raise errors.CheckFailedError(_SORRY)
        return await self.message.fetch()
