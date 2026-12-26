"""What commands, buttons and forms get to answer a person."""

import abc
import asyncio
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
import contextlib
import logging
from typing import Any, Final, override

import msgspec

from phobos import errors
from phobos import events
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.interactions import answers

_log = logging.getLogger(__name__)

PATIENCE: Final = 2.0
"""The seconds without an answer until Phobos asks for more time.

Discord gives up after three.
"""

_NO_ANSWER: Final = "Done."


class Context(abc.ABC):
    """Who asked, where, and how to answer them.

    Slash commands, chat commands and tests each have their own kind. A
    new kind only says how to send, how to change, and what the person
    may do.
    """

    def __init__(
        self,
        *,
        user: models.User,
        member: models.Member | None = None,
        guild_id: models.Snowflake | None = None,
        channel_id: models.Snowflake | None = None,
    ) -> None:
        """Remembers who asked, and where.

        Args:
            user: The person.
            member: The same person, as the server knows them.
            guild_id: The server, or `None` in a direct message.
            channel_id: The channel.
        """
        self.user = user
        self.member = member
        """The person with their roles. None in a direct message."""

        self.guild_id = guild_id
        self.channel_id = channel_id
        self.is_private: bool = False
        """Whether only the person sees an answer without `private`.

        `ephemeral = True` on a command turns it on.
        """
        self.is_answered: bool = False
        """Whether the person got an answer."""

    async def respond(
        self,
        message: str | layouts.Message,
        *,
        components: Sequence[models.Component] = (),
        private: bool | None = None,
    ) -> None:
        """Answers the person. You can call it several times.

        Args:
            message: Text, or a whole message.
            components: Rows of buttons to add.
            private: Whether only the person who asked sees it. Without
                it, `is_private` decides.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        await self.send(
            _build(message, components),
            private=self.is_private if private is None else private,
        )
        self.is_answered = True

    async def update(
        self,
        message: str | layouts.Message,
        *,
        components: Sequence[models.Component] = (),
    ) -> None:
        """Changes the message with the button that someone clicked.

        In a command, it changes the first answer, or gives it. The
        message then looks exactly like the new one, so buttons that you
        do not name go away.

        Args:
            message: Text, or a whole message.
            components: Rows of buttons to add.
        """
        await self.change(_build(message, components))
        self.is_answered = True

    async def open_form(self, form: answers.FormPayload) -> None:
        """Opens a form in front of the person.

        It must be the first answer. So do this before slow work, and
        do that when the person sends the form. A form that comes from
        a button or a menu can `update` its message then.

        A kind of context that can open one overrides this.

        Args:
            form: What `build` of your `components.Form` returns.

        Raises:
            errors.CheckFailedError: There is no form in a chat message.
                The person reads what to do instead.
            errors.ComponentError: There is an answer already, or Phobos
                asked for more time. That happens after two seconds. Or
                the person comes from another form.
        """
        del form
        raise errors.CheckFailedError(
            "A chat message cannot open a form, so please use the slash "
            "command instead."
        )

    async def fetch_guild(self) -> models.Guild:
        """Asks Discord for the server, which has methods to change it.

        Example:
            guild = await context.fetch_guild()
            await guild.create_role(name="Mods")

        Raises:
            errors.CheckFailedError: This is a direct message. The
                person reads that.
        """
        if self.member is None:
            raise errors.CheckFailedError("This only works in a server.")
        return await self.member.fetch_guild()

    async def explain(self, text: str) -> None:
        """Says why something did not work. Phobos calls this.

        Only the person who asked sees it. A kind of context that has to
        do it in another way can override this.

        Args:
            text: One short sentence for that person.
        """
        await self.respond(text, private=True)

    @abc.abstractmethod
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        """Sends a message. People call `respond` instead.

        Args:
            message: What to send.
            private: Whether only the person who asked may see it.
        """

    @abc.abstractmethod
    async def change(self, message: layouts.Message) -> None:
        """Changes a message. People call `update` instead."""

    @abc.abstractmethod
    async def fetch_permissions(self) -> permissions_lib.Permissions:
        """Returns what the person may do in this channel."""

    def watch(self) -> contextlib.AbstractAsyncContextManager[None]:
        """Goes around the work, for a kind that shows it.

        Phobos calls this. It must not raise an error of its own.
        """
        return contextlib.nullcontext()

    async def finish(self, name: str) -> None:
        """Ends work that went well, but gave no answer.

        Phobos calls this inside `watch`. It must not raise an error of
        its own. Usually there is nothing to do.

        Args:
            name: What the log calls the work, such as `/play`.
        """
        del name


class InteractionContext(Context):
    """The context of everything that people use in Discord itself.

    You only call `respond`. The context works out whether that is the
    first answer, the one that replaces "thinking", or one more message.
    """

    def __init__(
        self, event: events.InteractionCreate, rest: answers.AnswerCalls
    ) -> None:
        """Reads who asked, but sends nothing yet.

        Args:
            event: What Discord sent.
            rest: What sends the answers, such as a `RESTClient`.

        Raises:
            errors.DecodeError: The event names no person.
        """
        super().__init__(
            user=event.person,
            member=event.member,
            guild_id=event.guild_id,
            channel_id=event.channel_id,
        )
        self.event = event
        self._answers = answers.Answers(event, rest)
        self._thinking: asyncio.Task[None] | None = None

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        await self._answers.send(message, private=private)

    @override
    async def change(self, message: layouts.Message) -> None:
        await self._answers.change(message, private=self.is_private)

    @override
    async def open_form(self, form: answers.FormPayload) -> None:
        await self._answers.open(form)
        self.is_answered = True

    @override
    async def fetch_permissions(self) -> permissions_lib.Permissions:
        """Returns what Discord sent with the interaction."""
        member = self.event.member
        nothing = permissions_lib.Permissions(0)
        return (member and member.permissions) or nothing

    @override
    @contextlib.asynccontextmanager
    async def watch(self) -> AsyncGenerator[None]:
        """Shows "thinking" when the work inside takes too long."""
        timer = asyncio.get_running_loop().call_later(PATIENCE, self._think)
        try:
            yield
        finally:
            timer.cancel()
            if self._thinking is not None:
                self._thinking.cancel()
                await asyncio.wait([self._thinking])

    @override
    async def finish(self, name: str) -> None:
        """Gives an answer, or Discord would say that the bot is broken.

        A click may do its work in silence.
        """
        if self.event.message is not None:
            await _try(lambda: self._answers.think(private=True))
            return
        _log.warning(
            "%s ended without an answer, so Phobos sent %r. "
            "Call context.respond(...).",
            name,
            _NO_ANSWER,
        )
        await _try(lambda: self.respond(_NO_ANSWER))

    def _think(self) -> None:
        self._thinking = asyncio.create_task(
            _try(lambda: self._answers.think(private=self.is_private))
        )


def _build(
    message: str | layouts.Message, components: Sequence[models.Component]
) -> layouts.Message:
    """Joins text and buttons into one message."""
    if isinstance(message, str):
        return layouts.Message(content=message, components=components)
    if not components:
        return message
    return msgspec.structs.replace(
        message, components=(*message.components, *components)
    )


async def _try(call: Callable[[], Coroutine[Any, Any, None]]) -> None:
    """Makes a call for nobody, so its error goes to the log.

    Args:
        call: A function and no coroutine, because a cancel can come
            before this starts. Then Python would warn about it.
    """
    try:
        await call()
    except Exception as error:  # `AnswerCalls` can be any object.
        _log.warning("Phobos could not answer by itself. %s", error)
