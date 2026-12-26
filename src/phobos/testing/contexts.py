"""Someone who uses a command in a test."""

from collections.abc import Mapping
import itertools
from typing import Any, Final, override

import msgspec

from phobos import errors
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.testing import calls

_NOTHING: Final = permissions_lib.Permissions(0)
_ids: Final = itertools.count(1)


class Answer(msgspec.Struct, frozen=True, kw_only=True):
    """One message that a command has sent."""

    message: layouts.Message
    """All of it, such as its embeds and buttons."""

    is_private: bool = False
    """Whether only the person who asked can see it."""

    @property
    def content(self) -> str:
        """The text of the message."""
        return self.message.content


class FakeContext(interactions.Context):
    """Pretends to be someone, and keeps every answer.

    `rest.calls` is what a command did with the methods of models, such
    as `member.ban`. See `FakeRESTClient`.

    Example:
        moderator = testing.FakeContext(
            allowed=permissions.Permissions.BAN_MEMBERS
        )
        answers = await testing.run(clean, moderator)
    """

    def __init__(
        self,
        *,
        allowed: permissions_lib.Permissions = _NOTHING,
        user: models.User | None = None,
        guild_id: int | None = 2,
        channel_id: int = 3,
        shared: Mapping[type[Any], Any] | None = None,
    ) -> None:
        """Says who it is, and where. All of it has a default.

        Args:
            allowed: What the person may do in the channel.
            user: The person. Without one, it is somebody new, so nobody
                has to wait for the cooldown of an earlier test. To test
                a cooldown, use one context several times.
            guild_id: The server. `None` is a direct message.
            channel_id: The channel.
            shared: What the bot shares, such as
                `{Database: Database(":memory:")}`.
        """
        if user is None:
            user = models.User(id=models.Snowflake(next(_ids)), username="ada")
        self.rest = calls.FakeRESTClient(guild_id=guild_id)
        """What the methods of models call, such as `user.send`."""

        member = None if guild_id is None else models.Member(user=user)
        super().__init__(
            user=self.rest.connect(user),
            member=self.rest.connect(member),
            guild_id=None if guild_id is None else models.Snowflake(guild_id),
            channel_id=models.Snowflake(channel_id),
        )
        self.allowed = allowed
        self.shared: dict[type[Any], Any] = dict(shared or {})
        self.answers: list[Answer] = []
        """Every answer of the last use, the oldest first."""

        self.form: interactions.FormPayload | None = None
        """The form that the command has opened."""

        self.is_in_chat: bool = False
        """Whether the person wrote in chat, where no form can open."""

    def start_again(self, *, in_chat: bool = False) -> None:
        """Forgets the last use. `run` and `say` call this."""
        self.answers = []
        self.rest.calls = []
        self.form = None
        self.is_in_chat = in_chat
        self.is_answered = self.is_private = False

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        layouts.check(message)
        self.answers.append(Answer(message=message, is_private=private))

    @override
    async def change(self, message: layouts.Message) -> None:
        layouts.check(message)
        is_private = self.is_private
        if self.answers:  # Nobody can change who sees a message.
            is_private = self.answers[0].is_private
        self.answers[:1] = [Answer(message=message, is_private=is_private)]

    @override
    async def open_form(self, form: interactions.FormPayload) -> None:
        if self.is_in_chat:
            await super().open_form(form)
        if self.is_answered:
            raise errors.ComponentError(
                "There is an answer already, and a form must be the first one."
            )
        self.form = form
        self.is_answered = True

    @override
    async def fetch_permissions(self) -> permissions_lib.Permissions:
        return self.allowed
