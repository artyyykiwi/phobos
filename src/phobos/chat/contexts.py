"""How a command answers someone who wrote it into a chat message."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import functools
import logging
from typing import Final, override

from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.chat import answers

_log = logging.getLogger(__name__)

PATIENCE: Final = 2.0
"""The seconds without an answer until the person sees "typing"."""

TYPING_PAUSE: Final = 8.0
"""The seconds until Phobos shows it again. It lasts for ten."""

_IN_A_DIRECT_MESSAGE: Final = (
    permissions_lib.Permissions.ATTACH_FILES
    | permissions_lib.Permissions.EMBED_LINKS
    | permissions_lib.Permissions.MENTION_EVERYONE
    | permissions_lib.Permissions.USE_EXTERNAL_EMOJIS
)
"""What the bot may do there. Discord writes the same into a slash
command from its direct messages.
"""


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

    def __init__(
        self, event: events.MessageCreate, rest: answers.ChatCalls
    ) -> None:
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
            message=event,
        )
        self.event = event
        self._known_bot_id: models.Snowflake | None = None
        self._rest = rest
        self._answers = answers.Answers(event, rest)
        self._typing: asyncio.Task[None] | None = None

    @functools.cached_property
    def bot_id(self) -> models.Snowflake | None:
        """The bot itself, so that it can ask what it may do.

        The reader fills this in.
        """
        return self._known_bot_id

    def meet_bot(self, bot_id: models.Snowflake) -> None:
        """Says which bot this is. A `ChatReader` calls this.

        Args:
            bot_id: The bot. If the context has a `bot_id` of its own,
                that one stays.
        """
        if vars(self).get("bot_id") is self._known_bot_id:
            vars(self).pop("bot_id", None)  # Somebody looked too early.
        self._known_bot_id = bot_id

    @override
    async def explain(self, text: str) -> None:
        """Replies in the channel, unless the whole command is private.

        A direct message for each small mistake would be too much.
        """
        await self.respond(text)

    @override
    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> interactions.Answer | None:
        self._check_sending(message, private)
        self._stop_typing()
        return await self._answers.send(message, private=private)

    @override
    async def change(self, message: layouts.Message) -> None:
        self._stop_typing()
        await self._answers.change(message, private=self.is_private)

    @override
    async def delete(self) -> None:
        await self._answers.delete()

    @override
    async def fetch_channel(self) -> models.Channel:
        return await self._rest.get_channel(self.event.channel_id)

    @override
    async def fetch_own_permissions(self) -> permissions_lib.Permissions:
        """Asks Discord what the bot may do in this channel.

        Raises:
            errors.NotConnectedError: Nobody has said which bot this is.
        """
        if self.guild_id is None:
            return _IN_A_DIRECT_MESSAGE
        if self.bot_id is None:
            raise errors.NotConnectedError(
                "This context does not know which bot it belongs to. A "
                "ChatReader tells it, as soon as it has got the event Ready. "
                "Without one, write its ID into context.bot_id."
            )
        return await self._rest.fetch_permissions(
            self.event.channel_id, self.bot_id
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


# See `interactions.InteractionContext`.
ChatContext.send.__kwdefaults__ = {"private": None}
