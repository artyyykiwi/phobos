"""What commands, buttons and forms get to answer a person."""

import abc
import asyncio
from collections.abc import AsyncGenerator, Callable, Coroutine
import contextlib
import functools
import logging
from typing import Any, Final, Unpack, override

import msgspec

from phobos import errors
from phobos import events
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.interactions import answers
from phobos.interactions import sent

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
        message: models.Message | None = None,
        locale: models.Locale | None = None,
    ) -> None:
        """Remembers who asked, and where.

        Args:
            user: The person.
            member: The same person, as the server knows them.
            guild_id: The server, or `None` in a direct message.
            channel_id: The channel.
            message: The message with the button, or the one in chat.
            locale: The language of the person, if anybody knows it.
        """
        self.user = user
        self.member = member
        """The person with their roles. None in a direct message."""

        self.guild_id = guild_id
        self.channel_id = channel_id
        self._given_message = message
        self._given_locale = locale
        self.is_private: bool = False
        """Whether only the person sees an answer without `private`.

        `ephemeral = True` on a command turns it on.
        """
        self.is_answered: bool = False
        """Whether the person got an answer."""

    # No attributes, because a context from before 0.0.4 may have a
    # property or a method of its own with one of these names.
    @functools.cached_property
    def message(self) -> models.Message | None:
        """The message with the button that someone clicked.

        In chat, it is the one with the command. None after a slash
        command.
        """
        return self._given_message

    @functools.cached_property
    def locale(self) -> models.Locale | None:
        """The language of the person.

        None in chat, where Discord does not say it.
        """
        return self._given_locale

    async def respond(
        self,
        message: str | layouts.Embed | layouts.Message = "",
        *,
        private: bool | None = None,
        **parts: Unpack[models.MessageParts],
    ) -> sent.Answer:
        """Answers the person. You can call it several times.

        Example:
            await context.respond("Sure?", components=[yes, no])

            answer = await context.respond("Working ...")
            await answer.edit("Finished.")

        Args:
            message: Text, an embed, or a whole message. It can be
                missing if there is something else, such as `files`.
            private: Whether only the person who asked sees it. Without
                it, `is_private` decides.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`. If Phobos
                had to ask for more time, `silent` comes too late.

        Returns:
            This answer, to change it, to delete it, or to get its
            message. You can ignore it. It costs no call.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        layouts.check_words("respond", parts, "private")
        answer = await self.send(
            layouts.join(message, **parts),
            private=self.is_private if private is None else private,
        )
        self.is_answered = True
        if answer is None:
            return sent.UnreachableAnswer(
                f"{type(self).__name__}.send", "an interactions.Answer"
            )
        return answer

    async def update(
        self,
        message: str | layouts.Embed | layouts.Message,
        **parts: Unpack[models.MessageParts],
    ) -> None:
        """Changes the message with the button that someone clicked.

        In a command, it changes the first answer, or gives it. The
        message then looks exactly like the new one, so buttons that you
        do not name go away.

        Args:
            message: Text, an embed, or a whole message.
            **parts: What else belongs to it, as in `respond`. A change
                cannot be `silent`. An old message cannot get a `poll`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
        """
        layouts.check_words("update", parts)
        whole = layouts.join(message, **parts)
        # Always, and not only when there is an answer already. Whether
        # a wish works must not depend on the moment.
        layouts.check(whole, edits="answer")
        await self.change(whole)
        self.is_answered = True

    async def delete(self) -> None:
        """Deletes the message with the button that someone clicked.

        That also works after a form that a button has opened. In a
        command, it deletes the first answer. To delete another one, use
        what `respond` has returned.

        Example:
            @app.button("close", "Close")
            async def close(context: bot.Context) -> None:
                await context.delete()

        Raises:
            errors.CommandError: There is no answer yet.
            errors.UnauthorizedError: The 15 minutes for a slash command
                or a click are over.
            errors.NotFoundError: It is deleted already.
        """
        raise self._miss("delete")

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

    async def fetch_guild(
        self, *, with_counts: models.Maybe[bool] = msgspec.UNSET
    ) -> models.Guild:
        """Asks Discord for the server, which has methods to change it.

        Example:
            guild = await context.fetch_guild()
            await guild.create_role(name="Mods")

        Args:
            with_counts: Whether to tell about how many members there
                are and how many are online, in
                `guild.approximate_member_count` and
                `guild.approximate_presence_count`.

        Raises:
            errors.CheckFailedError: This is a direct message. The
                person reads that.
        """
        if self.member is None:
            raise errors.CheckFailedError("This only works in a server.")
        return await self.member.fetch_guild(with_counts=with_counts)

    async def fetch_channel(self) -> models.Channel:
        """Returns the channel, which has methods to write into it.

        After a slash command or a click, it is what Discord has sent,
        so this makes no call. Such a channel has only a part of the
        fields, and `await channel.fetch()` gets the others. In chat,
        this asks Discord.

        Example:
            channel = await context.fetch_channel()
            await channel.send("This is for everybody.")

        Raises:
            errors.CheckFailedError: Discord names no channel. The
                person reads that.
        """
        raise self._miss("fetch_channel")

    async def fetch_own_permissions(self) -> permissions_lib.Permissions:
        """Returns what the bot may do in this channel.

        `hooks.BotNeeds` is a check that does it for you. After a slash
        command or a click, Discord has sent it already. In chat, this
        asks Discord.

        Example:
            mine = await context.fetch_own_permissions()
            if mine.allows(permissions.Permissions.MANAGE_MESSAGES):
                ...
        """
        raise self._miss("fetch_own_permissions")

    async def check_rank(self, who: models.Member | models.Role) -> None:
        """Refuses the person if they do not stand above somebody.

        Discord looks only at the rank of the bot. So without this, a
        moderator could use the bot to ban the moderators above them.

        It asks Discord for the roles of the server, which is one call.

        Example:
            await context.check_rank(who)
            await who.ban()

        Args:
            who: A member of this server, or one of its roles.

        Raises:
            errors.CheckFailedError: `who` has the same rank or a higher
                one, or it is the person. Or this is a direct message.
                The person reads that.
        """
        guild = await self.fetch_guild()
        if self.member is None or not guild.outranks(self.member, who):
            below = (
                "a role below your highest one"
                if isinstance(who, models.Role)
                else "somebody who stands below you"
            )
            raise errors.CheckFailedError(f"You can only do this to {below}.")

    async def explain(self, text: str) -> None:
        """Says why something did not work. Phobos calls this.

        Only the person who asked sees it. A kind of context that has to
        do it in another way can override this.

        Args:
            text: One short sentence for that person.
        """
        await self.respond(text, private=True)

    @abc.abstractmethod
    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> sent.Answer | None:
        """Sends a message. People call `respond` instead.

        Args:
            message: What to send.
            private: Whether only the person who asked may see it.

        Returns:
            The answer. With None, `respond` still works, but nobody can
            change or delete this answer later.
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

    def _check_sending(self, message: object, private: object) -> None:
        """Refuses `context.send("Hi")`, as other libraries have it.

        Args:
            message: What `send` got.
            private: The same. None if it is missing.

        Raises:
            errors.CommandError: Somebody means `respond`.
        """
        if private is None or not isinstance(message, layouts.Message):
            raise errors.CommandError(
                "context.send is for Phobos itself. Write await "
                'context.respond("Hi").'
            )

    def _check_form(self, form: object) -> None:
        """Refuses what `open_form` cannot open.

        Raises:
            errors.ComponentError: Somebody forgot to `build` the form.
        """
        answers.check_form(form)

    def _miss(self, method: str) -> errors.PhobosError:
        """Says what a kind of context from somebody else cannot do."""
        kind = type(self).__name__
        return errors.NotConnectedError(
            f"{kind} has no {method}() of its own, so this cannot work. "
            f"Write one into the class {kind}."
        )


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
            message=event.message,
            locale=event.locale,
        )
        self.event = event
        self._answers = answers.Answers(event, rest)
        self._thinking: asyncio.Task[None] | None = None

    @override
    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> sent.Answer | None:
        self._check_sending(message, private)
        return await self._answers.send(message, private=private)

    @override
    async def change(self, message: layouts.Message) -> None:
        await self._answers.change(message, private=self.is_private)

    @override
    async def delete(self) -> None:
        await self._answers.delete()
        self.is_answered = True

    @override
    async def open_form(self, form: answers.FormPayload) -> None:
        self._check_form(form)
        await self._answers.open(form)
        self.is_answered = True

    @override
    async def fetch_channel(self) -> models.Channel:
        if self.event.channel is None:
            raise errors.CheckFailedError("This only works in a channel.")
        return self.event.channel

    @override
    async def fetch_own_permissions(self) -> permissions_lib.Permissions:
        return self.event.app_permissions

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


async def _try(call: Callable[[], Coroutine[Any, Any, object]]) -> None:
    """Makes a call for nobody, so its error goes to the log.

    Args:
        call: A function and no coroutine, because a cancel can come
            before this starts. Then Python would warn about it.
    """
    try:
        await call()
    except Exception as error:  # `AnswerCalls` can be any object.
        _log.warning("Phobos could not answer by itself. %s", error)


# So `send("Hi")` reaches the sentence about `respond`. In the signature
# this would allow it, and the `send` of an older class would not fit.
InteractionContext.send.__kwdefaults__ = {"private": None}
