"""What `respond` returns: one answer that can change or go."""

import abc
from typing import Unpack, override

from phobos import errors
from phobos import layouts
from phobos import models


class Answer(abc.ABC):
    """One answer that somebody got from `context.respond`.

    Nothing about it asks Discord by itself. Each method is one call.

    An answer to a slash command, a button or a form can change for 15
    minutes, also a private one. Who sees it never changes.

    Example:
        answer = await context.respond("Working ...")
        await answer.edit("Finished.")
    """

    async def edit(
        self,
        message: str | layouts.Embed | layouts.Message,
        **parts: Unpack[models.MessageParts],
    ) -> None:
        """Changes the answer, so that it looks just like the new one.

        Buttons, embeds and files that you do not name go away.

        Args:
            message: Text, an embed, or a whole message.
            **parts: What else belongs to it, as in `respond`. A change
                cannot be `silent`, and it cannot bring a `poll`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
            errors.UnauthorizedError: The 15 minutes are over.
            errors.NotFoundError: The answer is deleted.
        """
        layouts.check_words("edit", parts)
        whole = layouts.join(message, **parts)
        layouts.check(whole, edits="message")
        await self.change(whole)

    @abc.abstractmethod
    async def change(self, message: layouts.Message) -> None:
        """Changes the answer. People call `edit` instead."""

    @abc.abstractmethod
    async def delete(self) -> None:
        """Deletes the answer.

        Raises:
            errors.UnauthorizedError: The 15 minutes are over.
            errors.NotFoundError: It is deleted already.
        """

    @abc.abstractmethod
    async def fetch_message(self) -> models.Message:
        r"""Asks Discord for the message, for example to react to it.

        Example:
            answer = await context.respond("Tea or coffee?")
            message = await answer.fetch_message()
            await message.react("\N{HOT BEVERAGE}")

        This message knows nothing of the 15 minutes, so you can still
        change it tomorrow. But that needs a channel in which the bot
        is. And with a private answer to a slash command or a click, the
        methods of the message do not work. Only this object can reach
        it.

        Raises:
            errors.CheckFailedError: The answer could not be delivered.
                The person reads that.
            errors.UnauthorizedError: The 15 minutes are over.
            errors.NotFoundError: The answer is deleted.
        """


class UnreachableAnswer(Answer):
    """An answer that arrived, but nobody knows which message it is.

    So answering still works with code that returns nothing. Only who
    wants to do more with the answer hears about it.
    """

    def __init__(self, culprit: str, wanted: str) -> None:
        """Remembers what to say.

        Args:
            culprit: The method that returned nothing.
            wanted: What it has to return.
        """
        self._problem = (
            f"{culprit} returned nothing, so nobody knows which message this "
            f"answer is. Let it return {wanted}."
        )

    @override
    async def change(self, message: layouts.Message) -> None:
        raise errors.NotConnectedError(self._problem)

    @override
    async def delete(self) -> None:
        raise errors.NotConnectedError(self._problem)

    @override
    async def fetch_message(self) -> models.Message:
        raise errors.NotConnectedError(self._problem)
