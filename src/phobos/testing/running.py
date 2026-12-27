"""Uses commands as a person would, but without any network."""

from collections.abc import Iterator, Mapping
import itertools
import re
from typing import Any, Final, override

from phobos import chat
from phobos import commands as commands_lib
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
            person, a channel or a role is an ID. For an option of the
            type `models.Member` it is one, and a file is a
            `models.Attachment`.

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
    stage = _Stage(context, (command,))
    found = commands_lib.FoundCommand(
        command=command,
        path=(command.name,),
        checks=tuple(command.checks),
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
    in the message counts as one that the person can see.

    Example:
        assert await testing.say("!add 2 3", add) == ["5"]

    Args:
        text: The whole message.
        *commands: What the bot has, also groups.
        context: Who writes it.

    Returns:
        The text of every answer. It is empty if the message names no
        command.

    Raises:
        errors.CommandError: Something in a command is wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        Exception: What the command raised and nobody has handled.
    """
    context = context or contexts.FakeContext()
    context.start_again(in_chat=True)
    stage = _Stage(context, commands)
    await _Reader(stage.registry, context).handle(message(text, context))
    return [answer.content for answer in stage.finish()]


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


class _Stage:
    """A bot with some commands, for one use."""

    def __init__(
        self,
        context: contexts.FakeContext,
        commands: tuple[commands_lib.AnyCommand, ...],
    ) -> None:
        """Adds the commands, as a bot does."""
        self._context = context
        self._error: Exception | None = None
        supervisor = interactions.Supervisor()
        supervisor.error_handler = self._keep_error
        self.registry = commands_lib.CommandRegistry(
            _NO_CALLS, shared=_Everything(), supervisor=supervisor
        )
        for command in commands:
            self.registry.add(command)
        # No shared value can help against these, so they come first.
        if mistakes := self.registry.list_missing():
            raise errors.CommandError(" ".join(mistakes))
        self.registry.shared = shared_lib.Values()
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

    @override
    def list_missing(self, owner: str, needs: Mapping[str, type]) -> list[str]:
        return []


class _Channels:
    """Says that every channel is in this server, and can be seen."""

    def __init__(self, guild_id: models.Snowflake | None) -> None:
        """Remembers the server."""
        self._guild_id = guild_id

    async def get_channel(self, channel_id: int) -> models.Channel:
        """Returns any channel."""
        return models.Channel(
            id=models.Snowflake(channel_id), guild_id=self._guild_id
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
        rest: Any = _Channels(context.guild_id)  # Nothing else asks.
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
