"""Someone who uses a command in a test."""

from collections.abc import Generator, Mapping, Sequence
import contextlib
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
_EVERYTHING: Final = ~_NOTHING

# Far away from the small numbers that a test makes up itself.
_ids: Final = itertools.count(1_000_001)
_OWNER: Final = models.Snowflake(1_000_000)


class Answer(msgspec.Struct, frozen=True, kw_only=True):
    """One message that a command has sent."""

    message: layouts.Message
    """All of it, such as its embeds and buttons."""

    is_private: bool = False
    """Whether only the person who asked can see it."""

    is_deleted: bool = False
    """Whether the command has deleted it again."""

    @property
    def content(self) -> str:
        """The text of the message."""
        return self.message.content


class FakeAnswer(interactions.Answer):
    """What `respond` returns in a test. It changes `answers`."""

    def __init__(
        self,
        answers: list[Answer],
        answer: Answer,
        *,
        rest: calls.FakeRESTClient,
        channel_id: int | None,
    ) -> None:
        """Puts the answer to the others.

        Args:
            answers: Where the test looks.
            answer: How it looks at first.
            rest: What the methods of its message call.
            channel_id: Where it is.
        """
        answers.append(answer)
        self._answers = answers
        self._answer = answer
        self._rest = rest
        self._channel_id = channel_id
        self._id = next(_ids)

    @override
    async def change(self, message: layouts.Message) -> None:
        layouts.check(message, edits="message")
        self._replace(msgspec.structs.replace(self._answer, message=message))

    @override
    async def delete(self) -> None:
        self._replace(msgspec.structs.replace(self._answer, is_deleted=True))

    @override
    async def fetch_message(self) -> models.Message:
        self._check_there()
        payload = layouts.MessagePayload.new(
            self._answer.message, private=self._answer.is_private
        )
        fields = msgspec.json.decode(models.encode(payload)) | {
            "id": self._id,
            "channel_id": self._channel_id or 0,
            "author": {"id": 1, "username": "phobos", "bot": True},
        }
        return self._rest.connect(models.convert(fields, models.Message))

    def _replace(self, answer: Answer) -> None:
        """Puts another one into the same place."""
        self._check_there()
        self._answers[:] = [
            answer if one is self._answer else one for one in self._answers
        ]
        self._answer = answer

    def _check_there(self) -> None:
        """Raises what Discord says about a deleted message."""
        if self._answer.is_deleted:
            raise _not_found()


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
        bot_allowed: permissions_lib.Permissions = _EVERYTHING,
        user: models.User | None = None,
        roles: Sequence[models.Role] = (),
        guild: models.Guild | None = None,
        guild_id: int | None = 2,
        channel: models.Channel | None = None,
        channel_id: int = 3,
        message: models.Message | None = None,
        locale: models.Locale | None = None,
        shared: Mapping[type[Any], Any] | None = None,
    ) -> None:
        """Says who it is, and where. All of it has a default.

        Args:
            allowed: What the person may do in the channel.
            bot_allowed: What the bot itself may do there. Without it,
                the bot may do everything.
            user: The person. Without one, it is somebody new, so nobody
                has to wait for the cooldown of an earlier test. To test
                a cooldown, use one context several times.
            roles: The roles of the person, such as
                `[models.Role(id=models.Snowflake(7), position=3)]`. The
                server has them too.
            guild: The server, if the test needs more of it than its ID,
                such as the roles of other people. Somebody else is its
                owner, unless it has an `owner_id`.
            guild_id: The server, if `guild` does not say it. `None` is
                a direct message.
            channel: The channel, if the test needs more than its ID.
            channel_id: The channel, if `channel` does not say it.
            message: The message with the button, for the test of a
                click. `update` and `delete` are about this one then.
            locale: The language of the person.
            shared: What the bot shares, such as
                `{Database: Database(":memory:")}`.

        Raises:
            ValueError: A direct message has no `guild` and no `roles`.
        """
        if guild_id is None and (guild or roles):
            raise ValueError(
                "guild_id=None is a direct message, and that has no server "
                "and no roles. Leave out guild= and roles=, or guild_id=."
            )
        if user is None:
            user = models.User(id=models.Snowflake(next(_ids)), username="ada")
        if guild is None and guild_id is not None:
            guild = models.Guild(id=models.Snowflake(guild_id))
        home = None if guild is None else guild.id
        self.rest = calls.FakeRESTClient(guild_id=home)
        """What the methods of models call, such as `user.send`."""

        member = None
        if guild is not None:
            self.rest.answers["get_guild"] = _complete(guild, roles)
            ids = tuple(role.id for role in roles)
            member = models.Member(user=user, roles=ids)
        if channel is None:
            channel = models.Channel(
                id=models.Snowflake(channel_id),
                type=models.ChannelType.DM
                if guild is None
                else models.ChannelType.GUILD_TEXT,
                guild_id=home,
            )
        super().__init__(
            user=self.rest.connect(user),
            member=self.rest.connect(member),
            guild_id=home,
            channel_id=channel.id,
            message=self.rest.connect(message),
            locale=locale,
        )
        self._channel = self.rest.connect(channel)
        """What `fetch_channel` returns."""

        self.allowed = allowed
        self.bot_allowed = bot_allowed
        self.shared: dict[type[Any], Any] = dict(shared or {})
        self.answers: list[Answer] = []
        """Every answer of the last use, the oldest first."""

        self.form: interactions.FormPayload | None = None
        """The form that the command has opened."""

        self.is_in_chat: bool = False
        """Whether the person wrote in chat, where no form can open."""

        self.is_in_form: bool = False
        """Whether the person sent a form, where no other can open."""

        self._first: FakeAnswer | None = None
        """What `update` changes."""

        self._is_first_private = False

    def start_again(self, *, in_chat: bool = False) -> None:
        """Forgets the last use. `run`, `click` and others call this."""
        self.answers = []
        self.rest.calls = []
        self.form = None
        self.is_in_chat = in_chat
        self.is_in_form = False
        self.is_answered = self.is_private = False
        self._first = None
        self._is_first_private = False

    def find_message(self) -> models.Message | None:
        """Returns the message with the button, if the test gave one.

        A class of your own can have another `message`.
        """
        message = vars(self).get("message", self._given_message)
        if message is None or isinstance(message, models.Message):
            return message
        return self._given_message

    @contextlib.contextmanager
    def lend(self, message: models.Message) -> Generator[None]:
        """Gives the context a message for one use. `say` calls this.

        Args:
            message: What `message` of the context is until the end. If
                the class has its own, that one stays.
        """
        before = self.find_message()
        self._replace_message(message)
        try:
            yield
        finally:
            self._replace_message(before)

    @override
    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> interactions.Answer | None:
        self._check_sending(message, private)
        layouts.check(message)
        answer = self._answer(message, private=private)
        if self._first is None and not self._is_click:
            self._is_first_private |= private
            if private is self._is_first_private:
                self._first = answer
        return answer

    @override
    async def change(self, message: layouts.Message) -> None:
        if (first := self._find_first()) is not None:
            await first.change(message)
            return
        layouts.check(message, edits="answer")
        await self.send(
            message, private=self.is_private or self._is_first_private
        )

    @override
    async def delete(self) -> None:
        first = self._find_first()
        if first is None:
            raise errors.CommandError(
                "There is no first answer that context.delete() could "
                "delete. Call context.respond(...) first, or delete what it "
                "returned."
            )
        await first.delete()
        self.is_answered = True
        if not self._is_click:
            self._first = None

    @override
    async def open_form(self, form: interactions.FormPayload) -> None:
        if self.is_in_chat:
            await super().open_form(form)
        self._check_form(form)
        if self.is_in_form:
            raise errors.ComponentError(
                "Discord cannot open a form from another form. Answer with a "
                "button, and open the next form from there."
            )
        if self.is_answered:
            raise errors.ComponentError(
                "There is an answer already, and a form must be the first one."
            )
        self.form = form
        self.is_answered = True

    @override
    async def fetch_channel(self) -> models.Channel:
        return self._channel

    @override
    async def fetch_own_permissions(self) -> permissions_lib.Permissions:
        return self.bot_allowed

    @override
    async def fetch_permissions(self) -> permissions_lib.Permissions:
        return self.allowed

    @property
    def _is_click(self) -> bool:
        return self.find_message() is not None and not self.is_in_chat

    def _replace_message(self, message: models.Message | None) -> None:
        kept = vars(self).get("message")
        if kept is None or isinstance(kept, models.Message):
            vars(self).pop("message", None)
        self._given_message = message

    def _find_first(self) -> FakeAnswer | None:
        """Returns what `update` and `delete` are about, if it is there.

        The message with a button comes into `answers` when the code
        does something to it.

        Raises:
            errors.NotFoundError: The first answer was a form. Discord
                has nothing then that could change.
        """
        if self.form is not None:
            raise _not_found()
        message = None if self.is_in_chat else self.find_message()
        if self._first is None and message is not None:
            self._first = self._answer(
                layouts.Message(content=message.content),
                private=models.MessageFlags.EPHEMERAL in message.flags,
            )
        return self._first

    def _answer(
        self, message: layouts.Message, *, private: bool
    ) -> FakeAnswer:
        return FakeAnswer(
            self.answers,
            Answer(message=message, is_private=private),
            rest=self.rest,
            channel_id=self.channel_id,
        )


# See `interactions.InteractionContext`.
FakeContext.send.__kwdefaults__ = {"private": None}


def _not_found() -> errors.NotFoundError:
    """Builds what Discord says about a message that is not there."""
    return errors.NotFoundError(
        "The answer", status=404, code=10008, text="Unknown Message"
    )


def _complete(
    guild: models.Guild, roles: Sequence[models.Role]
) -> models.Guild:
    """Adds what every real server has: an owner, and `@everyone`.

    Args:
        guild: What the test gave.
        roles: More roles that it has.
    """
    everyone = models.Role(id=guild.id, name="@everyone")
    known = {role.id: role for role in (everyone, *roles, *guild.roles)}
    return models.replace(
        guild,
        owner_id=guild.owner_id or _OWNER,
        roles=tuple(known.values()),
    )
