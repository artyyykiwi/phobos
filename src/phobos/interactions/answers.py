"""Sends the answers to one interaction, in the order Discord wants.

The first answer is due within three seconds, and there is only one.
Everything after it changes that answer or sends a new message.
"""

import asyncio
from collections.abc import Mapping
import enum
from typing import Protocol

from phobos import errors
from phobos import events
from phobos import layouts
from phobos import models


class FormPayload(models.Model, frozen=True, kw_only=True):
    """A form as Discord's JSON. `components.Form.build` makes one."""

    custom_id: str
    """Comes back with the form. 1 to 100 characters."""

    title: str
    """1 to 45 characters."""

    components: tuple[models.Component, ...]
    """1 to 5, such as a `models.Label` with a field in it."""


class AnswerCalls(Protocol):
    """The calls that answer an interaction.

    `RESTClient` has them. Any other object with them works too.
    """

    async def create_answer(
        self,
        interaction_id: int,
        token: models.Secret,
        kind: int,
        data: (
            layouts.Message | FormPayload | Mapping[str, object] | None
        ) = None,
        *,
        private: bool = False,
    ) -> None:
        """Gives the first answer."""
        ...

    async def edit_answer(
        self,
        application_id: int,
        token: models.Secret,
        message: layouts.Message,
        *,
        message_id: int | None = None,
    ) -> object:
        """Changes the first answer, or the later one with this ID."""
        ...

    async def delete_answer(
        self, application_id: int, token: models.Secret
    ) -> object:
        """Deletes the first answer. It also ends "thinking"."""
        ...

    async def send_follow_up(
        self,
        application_id: int,
        token: models.Secret,
        message: layouts.Message,
        *,
        private: bool = False,
    ) -> models.Message:
        """Sends one more message."""
        ...


class AnswerKind(enum.IntEnum):
    """Discord's numbers for the first answer."""

    MESSAGE = 4
    THINKING = 5
    """The person sees that the bot works on it."""

    SEEN = 6
    """The person sees nothing. Only for a button, menu or form."""

    UPDATE = 7
    """Changes the message with the button."""

    SUGGESTIONS = 8
    FORM = 9
    """Opens a form. Another form cannot do this."""


class _Stage(enum.Enum):
    """How far the conversation is."""

    NEW = enum.auto()
    """Discord waits for the first answer."""

    THINKING = enum.auto()
    """Everybody waits for the message that replaces "thinking"."""

    REMOVED = enum.auto()
    """The message with "thinking" is gone, and nothing replaced it."""

    ANSWERED = enum.auto()


class Answers:
    """All answers to one interaction, one after the other.

    Two of them can start at the same moment, for example the answer of
    a command and "thinking". The lock lets the second one see what the
    first one did.
    """

    def __init__(
        self, event: events.InteractionCreate, rest: AnswerCalls
    ) -> None:
        """Prepares everything, but sends nothing."""
        self._event = event
        self._rest = rest
        self._lock = asyncio.Lock()
        self._stage = _Stage.NEW
        self._thinks_privately = False
        self._first: models.Snowflake | None = None
        """The first answer, if it is not where Discord expects it."""

    async def send(self, message: layouts.Message, *, private: bool) -> None:
        """Sends a message. It may replace "thinking"."""
        async with self._lock:
            if self._stage is _Stage.NEW and self._has_message:
                # After this, `change` still reaches the message with
                # the button. After a normal answer, it would not.
                await self._begin(AnswerKind.SEEN)
            if self._stage is not _Stage.ANSWERED:
                await self._send_first(message, private=private)
                return
            await self._rest.send_follow_up(
                *self._address, message, private=private
            )

    async def change(self, message: layouts.Message, *, private: bool) -> None:
        """Changes the message with the button, or the first answer.

        Args:
            message: How it looks from now on.
            private: Who sees it, if there is nothing to change yet.
        """
        async with self._lock:
            if self._stage is _Stage.ANSWERED:
                await self._edit(message)
            elif self._has_message:
                await self._begin(AnswerKind.UPDATE, message)
            else:
                await self._send_first(message, private=private)

    async def think(self, *, private: bool) -> None:
        """Asks for more time, unless there is an answer already.

        Args:
            private: Who sees that the bot is thinking.
        """
        async with self._lock:
            if self._stage is not _Stage.NEW:
                return
            if self._has_message:
                await self._begin(AnswerKind.SEEN)
            else:
                self._thinks_privately = private
                await self._begin(AnswerKind.THINKING, private=private)

    async def open(self, form: FormPayload) -> None:
        """Opens a form.

        Raises:
            errors.ComponentError: It is too late, or the person comes
                from a form.
        """
        if self._event.type is models.InteractionType.MODAL_SUBMIT:
            raise errors.ComponentError(
                "Discord cannot open a form from another form. Answer with a "
                "button, and open the next form from there."
            )
        async with self._lock:
            if self._stage is not _Stage.NEW:
                raise errors.ComponentError(
                    "A form must be the first answer, and there is one "
                    "already. Either this code answered before, or it took "
                    "more than two seconds, and then Phobos asked Discord for "
                    "more time. Open the form first. Slow work can wait until "
                    "the person sends it."
                )
            await self._begin(AnswerKind.FORM, form)

    @property
    def _has_message(self) -> bool:
        """Whether there is a message with the button."""
        return self._event.message is not None

    @property
    def _address(self) -> tuple[models.Snowflake, models.Secret]:
        return self._event.application_id, self._event.token

    async def _edit(self, message: layouts.Message) -> None:
        """Changes the first answer, or replaces "thinking"."""
        await self._rest.edit_answer(
            *self._address, message, message_id=self._first
        )
        self._stage = _Stage.ANSWERED

    async def _send_first(
        self, message: layouts.Message, *, private: bool
    ) -> None:
        """Sends the message that the person sees first."""
        if self._stage is _Stage.NEW:
            await self._begin(AnswerKind.MESSAGE, message, private=private)
            return
        if self._stage is _Stage.THINKING:
            if private is self._thinks_privately:
                await self._edit(message)
                return
            # Nobody can turn a public message into a private one. Even
            # a new message would take the place of "thinking", and
            # everybody could read it. So that must go first. After any
            # error, also "not found", it may still be there.
            await self._rest.delete_answer(*self._address)
            self._stage = _Stage.REMOVED
        sent = await self._rest.send_follow_up(
            *self._address, message, private=private
        )
        self._first = sent.id
        self._stage = _Stage.ANSWERED

    async def _begin(
        self,
        kind: AnswerKind,
        data: layouts.Message | FormPayload | None = None,
        *,
        private: bool = False,
    ) -> None:
        """Gives the first answer."""
        # After a cancel or a lost connection, Discord may have it. Then
        # it is safer to believe that the person sees something.
        self._stage = (
            _Stage.THINKING if kind is AnswerKind.THINKING else _Stage.ANSWERED
        )
        try:
            await self._rest.create_answer(
                self._event.id,
                self._event.token,
                kind,
                data,
                private=private,
            )
        except (errors.UnreachableError, errors.ServerError):
            raise
        except Exception:
            self._stage = _Stage.NEW
            raise
