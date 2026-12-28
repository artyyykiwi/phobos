"""Uses commands as a person would, but without any network."""

from collections.abc import Callable, Iterator, Mapping, Sequence
import itertools
import re
from typing import Any, Final, override

from phobos import chat
from phobos import commands as commands_lib
from phobos import components
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import shared as shared_lib
from phobos.testing import calls
from phobos.testing import contexts

_PREFIX: Final = "!"
_NO_CALLS: Final[Any] = object()
"""Nothing here calls Discord. A `FakeContext` keeps every answer."""

_ids: Final = itertools.count(1000)


async def run(
    command: commands_lib.Command,
    context: contexts.FakeContext | None = None,
    /,
    **options: object,
) -> list[contexts.Answer]:
    """Uses a slash command, with its checks and hooks.

    The checks and hooks of its group or plugin do not run, because the
    command does not know them. Give the whole group to `say`, and those
    of the group run too.

    Example:
        answers = await testing.run(add, a=2, b=3)
        assert answers[0].content == "5"

    Args:
        command: The command. For a right click, call its `run` with a
            context and what somebody clicked on.
        context: Who uses it. Without one, somebody who may do nothing
            special, in a server.
        **options: What the person enters, as Discord would send it. A
            person, a channel or a role is an ID. For an option that
            gives the command a whole object, such as `models.Member` or
            `commands.whole_role`, it is this object. A file is a
            `models.Attachment`, and a time a `datetime.timedelta` or a
            text such as `"10m"`.

    Returns:
        Every answer, the oldest first. A refusal is an answer too.

    Raises:
        errors.BadValueError: Discord would not let anybody enter that.
        errors.CommandError: Something in the command is wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        ValueError: `rest.answers` of the context misses an answer that
            the command needs.
        Exception: What the command raised and nobody has handled.
    """
    if not _is_command(command):
        raise errors.CommandError(
            f"testing.run cannot use {command!r}. Give it one command as an "
            "object, such as Roll(). testing.say can use a group too."
        )
    context = context or contexts.FakeContext()
    context.start_again()
    stage = Stage(context, commands_lib.CommandRegistry, [command])
    found = commands_lib.FoundCommand(
        command=command,
        path=(command.name,),
        checks=(*command.list_guards(), *command.checks),
        hooks=tuple(command.hooks),
    )
    values = {
        name: context.rest.connect(value)
        for name, value in _read(command, options).items()
    }
    await stage.registry.run(found, context, values)
    return stage.finish()


async def say(
    text: str,
    *commands: commands_lib.AnyCommand,
    context: contexts.FakeContext | None = None,
) -> list[str]:
    """Writes a chat message to a bot with the prefix `!`.

    The checks and hooks of a group run too. In a server, every channel
    in the message counts as a text channel that the person can see. The
    one in which they write counts as age-restricted. For another kind
    of channel, use `run` with a `models.Channel`.

    Example:
        assert await testing.say("!add 2 3", add) == ["5"]

    Args:
        text: The whole message.
        *commands: What the bot has, also groups.
        context: Who writes it.

    Returns:
        The text of every answer that is not deleted. It is empty if the
        message names no command.

    Raises:
        errors.CommandError: Something in a command is wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        Exception: What the command raised and nobody has handled.
    """
    context = context or contexts.FakeContext()
    context.start_again(in_chat=True)
    stage = Stage(context, commands_lib.CommandRegistry, commands)
    event = message(text, context)
    with context.lend(event):
        await _Reader(stage.registry, context).handle(event)
    return [
        answer.content for answer in stage.finish() if not answer.is_deleted
    ]


def message(
    text: str, context: contexts.FakeContext | None = None
) -> events.MessageCreate:
    """Returns the event of a message that somebody wrote.

    Example:
        dispatcher.dispatch(testing.message("hi"))

    Args:
        text: What they wrote. A person in it, such as `<@5>`, is in
            `mentions` too.
        context: Who wrote it, and where.
    """
    context = context or contexts.FakeContext()
    number = models.Snowflake(next(_ids))
    return context.rest.connect(
        events.MessageCreate(
            id=number,
            channel_id=context.channel_id or number,
            guild_id=context.guild_id,
            author=context.user,
            member=context.member,
            content=text,
            mentions=tuple(_find_mentions(text, context)),
        )
    )


class Stage[R: commands_lib.CommandRegistry | components.ComponentRegistry]:
    """A bot with some commands or one button, for one use."""

    def __init__(
        self,
        context: contexts.FakeContext,
        make_registry: Callable[..., R],
        things: Sequence[Any],
    ) -> None:
        """Adds the commands or the button, as a bot does."""
        self._context = context
        self._error: Exception | None = None
        supervisor = interactions.Supervisor()
        supervisor.error_handler = self._keep_error
        everything = _Everything()
        self.registry = make_registry(
            _NO_CALLS, shared=everything, supervisor=supervisor
        )
        for thing in things:
            self.registry.add(thing)
        # No shared value can help against these, so they come first.
        if mistakes := self.registry.list_missing():
            raise errors.CommandError(" ".join(mistakes))
        self.registry.shared = shared_lib.Values()
        for kind in filter(calls.is_client, everything.wanted):
            # A bot shares its own by itself.
            self.registry.shared.put(kind, context.rest.make_client(kind))
        for kind, value in context.shared.items():
            self.registry.shared.put(kind, value)
        if missing := self.registry.list_missing():
            raise errors.NotSharedError(
                f"{' '.join(missing)} In a test, that is "
                "testing.FakeContext(shared={...})."
            )

    def finish(self) -> list[contexts.Answer]:
        """Returns the answers, or raises what went wrong."""
        if self._error is not None:
            calls.explain(self._error, self._context.rest)
            raise self._error
        return self._context.answers

    async def _keep_error(
        self, _: interactions.Context, error: Exception
    ) -> None:
        """Gets every error that the command has not handled itself."""
        self._error = error


class _Everything(shared_lib.Values):
    """Says that every value is there, so only other mistakes count."""

    def __init__(self) -> None:
        """Starts without a question."""
        super().__init__()
        self.wanted = set[type[object]]()
        """What the commands have asked for."""

    @override
    def list_missing(self, owner: str, needs: Mapping[str, type]) -> list[str]:
        self.wanted.update(needs.values())
        return []


class _Everywhere:
    """Finds everything, and everybody can see every channel."""

    def __init__(self, context: contexts.FakeContext) -> None:
        """Remembers who asks, and where."""
        self._context = context

    async def get_channel(self, channel_id: int) -> models.Channel:
        """Returns any channel, also as one for adults."""
        return self._context.rest.connect(
            models.Channel(
                id=models.Snowflake(channel_id),
                guild_id=self._context.guild_id,
                name=f"channel{channel_id}",
                nsfw=True,
            )
        )

    async def get_user(self, user_id: int) -> models.User:
        """Returns anybody."""
        return self._context.rest.connect(
            models.User(
                id=models.Snowflake(user_id), username=f"person{user_id}"
            )
        )

    async def get_guild_role(self, guild_id: int, role_id: int) -> models.Role:
        """Returns any role."""
        del guild_id
        return self._context.rest.connect(
            models.Role(id=models.Snowflake(role_id), name=f"role{role_id}")
        )

    async def fetch_permissions(
        self, channel_id: int, user_id: int
    ) -> permissions.Permissions:
        """Returns only that the person sees the channel."""
        del channel_id, user_id
        return permissions.Permissions.VIEW_CHANNEL


class _Reader(chat.ChatReader):
    """Reads a message as usual, but answers into a fake context."""

    def __init__(
        self,
        registry: commands_lib.CommandRegistry,
        context: contexts.FakeContext,
    ) -> None:
        """Remembers who writes."""
        rest: Any = _Everywhere(context)  # Nothing here sends anything.
        super().__init__(registry, rest, prefix=_PREFIX)
        self._context = context

    @override
    def build_context(
        self, event: events.MessageCreate
    ) -> interactions.Context:
        return self._context


def _find_mentions(
    text: str, context: contexts.FakeContext
) -> Iterator[models.MentionedUser]:
    """Finds everybody in a text, as Discord does."""
    for number in dict.fromkeys(re.findall(r"<@!?([0-9]+)>", text)):
        yield models.MentionedUser(
            id=models.Snowflake(number),
            username=f"person{number}",
            member=models.Member() if context.guild_id else None,
        )


def _is_command(value: object) -> bool:
    """Whether this is a command. Type checkers can miss a mistake."""
    return isinstance(value, commands_lib.Command)


def _read(
    command: commands_lib.Command, given: dict[str, object]
) -> dict[str, Any]:
    """Checks the options, as Discord does before it sends them."""
    options = command.options
    for name in given:
        if name not in options:
            raise errors.BadValueError(
                f"{command.name} has no option {name!r}."
                f"{errors.did_you_mean(name, options)}"
            )
    for name, option in options.items():
        if option.is_required and name not in given:
            raise errors.BadValueError(f"{command.name} needs {name!r}.")
    return {
        name: options[name].read(name, value) for name, value in given.items()
    }
