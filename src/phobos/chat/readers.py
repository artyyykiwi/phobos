"""Finds commands in chat messages."""

from collections.abc import Callable, Coroutine, Sequence
import inspect
import logging
import textwrap
from typing import Any, Final, override

import msgspec

from phobos import callables
from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import listeners
from phobos import models
from phobos.chat import answers
from phobos.chat import contexts
from phobos.chat import places
from phobos.chat import reading

_log = logging.getLogger(__name__)

_LONGEST_ANSWER: Final = 2000

_WRITTEN: Final = (models.MessageType.DEFAULT, models.MessageType.REPLY)
"""What people write themselves. Discord writes all other messages."""

type Prefix = str | Sequence[str]
"""What stands before a command, such as `!`. There can be several."""

type _Found = commands.FoundCommand[commands.Command] | commands.FoundGroup


class _Order(msgspec.Struct, frozen=True, kw_only=True):
    """A message for the bot, without its prefix."""

    opening: str
    """What people read before a command when Phobos explains it."""

    text: str


class ChatReader(listeners.Listener):
    """Reads commands from chat messages, and runs them.

    Add it to a bot or a dispatcher like any other listener. Without
    them, give every event to `handle`.

    A mention of the bot always works as a prefix. Discord sends such a
    message even to bots without the Message Content intent.
    """

    def __init__(
        self,
        registry: commands.CommandRegistry,
        rest: answers.ChatCalls,
        *,
        prefix: Prefix = (),
    ) -> None:
        """Remembers where the commands are.

        Args:
            registry: The commands.
            rest: What sends the answers and asks about channels, such
                as a `RESTClient`.
            prefix: What stands before a command, such as `!`. It can be
                a list. Without it, people must mention the bot.

        Raises:
            errors.CommandError: `prefix_for` is an ordinary method, or
                one method takes other parameters than here.
            ValueError: A prefix is empty.
        """
        if not inspect.iscoroutinefunction(self.prefix_for):
            raise errors.CommandError(
                f"{type(self).__name__}.prefix_for: write it with async def, "
                "so it can wait."
            )
        for name in ("prefix_for", "build_context"):
            if problem := callables.find_method_problem(self, name):
                raise errors.CommandError(
                    f"{type(self).__name__}.{name}: {problem}"
                )
        self._prefixes = _list_prefixes(prefix)
        self.user: models.User | None = None
        """The bot itself. `handle` learns it when the bot connects."""

        self._registry = registry
        self._rest = rest
        self._supervisor = interactions.Supervisor()

    async def prefix_for(self, event: events.MessageCreate) -> Prefix:
        """Returns the prefix for a message. Override it for your own.

        For example, `event.guild_id` is the key to a prefix for each
        server. Phobos calls this for every message of a person, so
        remember what comes from a database.
        """
        del event
        return self._prefixes

    def build_context(
        self, event: events.MessageCreate
    ) -> interactions.Context:
        """Returns what the command gets. Override it for your own."""
        return contexts.ChatContext(event, self._rest)

    @override
    def provide_handlers(self) -> Sequence[listeners.Subscription]:
        return [
            *super().provide_handlers(),
            (events.Ready, self.handle),
            (events.MessageCreate, self.handle),
        ]

    async def handle(self, event: events.Event) -> None:
        """Runs the command in a message, and waits until it ends.

        It ignores all other events, all bots, and text that names no
        command. An error of a command does not get out.
        """
        if isinstance(event, events.Ready):
            self.user = event.user
        if not isinstance(event, events.MessageCreate):
            return
        if not _is_from_a_person(event):
            return
        for order in await self._list_orders(event):
            found = self._find(order)
            if found is not None:
                await self._follow(order, found, event)
                return

    async def _list_orders(self, event: events.MessageCreate) -> list[_Order]:
        """Cuts the prefix off, once for each prefix that fits.

        With the prefixes `!` and `!m`, `!music` can mean two things.
        """
        content = event.content
        if (bot := self.user) is not None:
            for mention in (f"<@{int(bot.id)}>", f"<@!{int(bot.id)}>"):
                if content.startswith(mention):
                    text = content.removeprefix(mention).lstrip()
                    return [_Order(opening=f"@{bot.display_name} ", text=text)]
        texts = [
            content.removeprefix(prefix).lstrip()
            for prefix in await self._find_prefixes(event)
            if content.startswith(prefix)
        ]
        return [
            _Order(opening=content.removesuffix(text), text=text)
            for text in texts
        ]

    async def _find_prefixes(
        self, event: events.MessageCreate
    ) -> Sequence[str]:
        """Returns the prefixes, or none after an error."""
        try:
            return _list_prefixes(
                await interactions.perform(self.prefix_for(event))
            )
        except Exception:  # Any code can be in there.
            _log.exception("%s.prefix_for failed", type(self).__name__)
            return ()

    def _find(self, order: _Order) -> _Found | None:
        """Finds the command, or a group without one of its commands."""
        # Phones like to start with a capital, but no name has one.
        words = [word.lower() for word in order.text.split()]
        return self._registry.find(words) or self._registry.find_group(words)

    async def _follow(
        self, order: _Order, found: _Found, event: events.MessageCreate
    ) -> None:
        """Runs the command, or explains how to write it."""
        context = self.build_context(event)
        if isinstance(context, contexts.ChatContext) and self.user:
            # Here, so that nobody forgets it in a `build_context`.
            context.meet_bot(self.user.id)
        if not isinstance(found, commands.FoundGroup):
            # What the command itself refuses goes the same way.
            context.is_private = found.command.ephemeral
        try:
            if found.is_nsfw:
                await interactions.perform(places.check_age(event, self._rest))
            if isinstance(found, commands.FoundGroup):
                name = order.opening + " ".join(found.path)
                names = ", ".join(found.names)
                raise errors.BadValueError(
                    f"`{name}` needs one of these after it: {names}."
                )
            values = await self._read(order, found, event)
        except errors.BadValueError as refusal:
            await self._explain(str(refusal), found, context)
        except Exception as error:  # `ChatCalls` can be any object.
            # This also tells the person what `check_age` refuses.
            await self._refuse(error, found, context)
        else:
            await self._registry.run(found, context, values)

    async def _read(
        self,
        order: _Order,
        found: commands.FoundCommand[commands.Command],
        event: events.MessageCreate,
    ) -> dict[str, Any]:
        """Returns the values for the options.

        Raises:
            errors.BadValueError: One of them is wrong. The text also
                says how to write the command.
        """
        size = len(found.path)
        text = "".join(order.text.split(maxsplit=size)[size:])
        options = found.command.options
        try:
            values = reading.read_all(
                options, text, event.attachments, event.mentions
            )
            return await interactions.perform(
                places.find_things(options, values, event, self._rest)
            )
        except errors.BadValueError as refusal:
            usage = order.opening + reading.write_usage(found.path, options)
            raise errors.BadValueError(f"{refusal} Usage: `{usage}`") from None

    async def _explain(
        self, text: str, found: _Found, context: interactions.Context
    ) -> None:
        """Tells the person what is wrong, if they may use it here.

        The text says what there is and what it takes. So whoever may
        not use it reads only that. This is no use, so no cooldown
        starts.
        """
        # The problem comes first, so the end can go. This also shortens
        # all the space that someone wrote after the prefix.
        short = textwrap.shorten(text, _LONGEST_ANSWER, placeholder=" ...")

        async def explain() -> None:
            found.check_server(context)
            # A check can need what a plugin has opened.
            async with found.track_suggestions(context):
                await found.check(context, is_use=False)
            raise errors.BadValueError(short)

        await self._supervise(explain, found, context)

    async def _refuse(
        self, problem: Exception, found: _Found, context: interactions.Context
    ) -> None:
        """Ends the use of a command with an error, before it has begun.

        The person reads a refusal. The log gets everything else.
        """

        async def refuse() -> None:
            found.check_server(context)
            raise problem

        await self._supervise(refuse, found, context)

    async def _supervise(
        self,
        work: Callable[[], Coroutine[Any, Any, None]],
        found: _Found,
        context: interactions.Context,
    ) -> None:
        """Does the work, and tells the person what it raises."""
        await self._supervisor.run(
            work, context, name=f"!{' '.join(found.path)}"
        )


def _is_from_a_person(event: events.MessageCreate) -> bool:
    """Whether someone wrote it who is no program.

    Otherwise two bots could answer each other forever. When someone
    makes a thread, its name is the text of a message by Discord.
    """
    return (
        not event.author.bot
        and event.webhook_id is None
        and event.type in _WRITTEN
    )


def _list_prefixes(prefix: Prefix) -> list[str]:
    """Returns all prefixes, also if there is only one.

    Raises:
        ValueError: One of them is empty.
    """
    prefixes = [prefix] if isinstance(prefix, str) else [*prefix]
    if not all(each.strip() for each in prefixes):
        raise ValueError(
            "A prefix cannot be empty, or every message would be a command. "
            "If only a mention should work, use prefix=()."
        )
    return prefixes
