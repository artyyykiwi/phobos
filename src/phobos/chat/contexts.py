"""How a command answers someone who wrote it into a chat message."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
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

PATIENCE: Final = 2.0
"""The seconds without an answer until the person sees "typing"."""

TYPING_PAUSE: Final = 8.0
"""The seconds until Phobos shows it again. It lasts for ten."""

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

    async def fetch_permissions(
        self, channel_id: int, user_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a member of a server may do in a channel."""
        ...


class ChatContext(interactions.Context):
    """The context of a command in a chat message.

    Every answer is a reply to that message. Where the bot may not read
    the history of the channel, it is an ordinary message.

    An answer pings nobody except the person who asked, because the text
    may repeat what they wrote. To ping more people, name them with
    `layouts.Mentions(users=[...])`.

    Nobody can hide a message in a channel. So a private answer goes to
    the person as a direct message. If they do not accept any, a reply
    says so, and nobody sees the answer.
    """

    def __init__(self, event: events.MessageCreate, rest: ChatCalls) -> None:
        """Reads who asked, but sends nothing yet.

        Args:
            event: The message with the command.
            rest: What sends the answers, such as a `RESTClient`.
        """
        super().__init__(
            user=event.author,
            member=event.member,
            guild_id=event.guild_id,
            channel_id=event.channel_id,
        )
        self.event = event
        self._rest = rest
        self._lock = asyncio.Lock()
        """Keeps the answers in order."""

        self._typing: asyncio.Task[None] | None = None
        self._first: models.Message | None = None
        """What `update` changes."""

        self._is_first_private = False
        """Whether the first answer was private, even if it is lost."""

    @override
    async def explain(self, text: str) -> None:
        """Replies in the channel, unless the whole command is private.

        A direct message for each small mistake would be too much.
        """
        await self.respond(text)

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self._stop_typing()
        async with self._lock:
            await self._send(message, private=private)

    @override
    async def change(self, message: layouts.Message) -> None:
        self._stop_typing()
        async with self._lock:
            if self._first is None:
                await self._send(
                    message, private=self.is_private or self._is_first_private
                )
                return
            await self._rest.edit_message(
                self._first.channel_id,
                self._first.id,
                self._spare_others(message),
            )

    @override
    async def fetch_permissions(self) -> permissions_lib.Permissions:
        """Asks Discord what the person may do in this channel."""
        if self.guild_id is None:
            return permissions_lib.Permissions(0)
        return await self._rest.fetch_permissions(
            self.event.channel_id, self.user.id
        )

    @override
    @contextlib.asynccontextmanager
    async def watch(self) -> AsyncGenerator[None]:
        """Shows "typing" while the person waits for an answer."""
        typing = asyncio.create_task(self._type())
        self._typing = typing
        try:
            yield
        finally:
            typing.cancel()
            await asyncio.wait([typing])

    async def _send(self, message: layouts.Message, *, private: bool) -> None:
        """Sends a message, and remembers the first one."""
        message = self._spare_others(message)
        if self._first is None:
            # After an error, `update` must not show it to everybody.
            self._is_first_private |= private
        if private and self.guild_id is not None:
            sent = await self._send_directly(message)
        else:
            sent = await self._reply(message)
        if self._first is None and private is self._is_first_private:
            self._first = sent

    async def _reply(self, message: layouts.Message) -> models.Message:
        """Sends a message that the whole channel sees."""
        channel_id = self.event.channel_id
        try:
            return await self._rest.send(
                channel_id, message, reply_to=self.event.id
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
            channel = await self._rest.open_direct_message(self.user.id)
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
            message.mentions, users=(self.user.id,)
        )
        return msgspec.structs.replace(message, mentions=mentions)

    def _stop_typing(self) -> None:
        # If "typing" came after the answer, it would stay for a while.
        if self._typing is not None:
            self._typing.cancel()

    async def _type(self) -> None:
        """Shows "typing" again and again, but not at once."""
        await asyncio.sleep(PATIENCE)
        try:
            while True:
                await self._rest.show_typing(self.event.channel_id)
                await asyncio.sleep(TYPING_PAUSE)
        except Exception as error:  # `ChatCalls` can be any object.
            _log.warning("Phobos could not show that it types. %s", error)
