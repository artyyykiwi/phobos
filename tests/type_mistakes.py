"""Right and wrong code for the type checkers.

`test_typing.py` runs mypy and pyright on this file. They must complain
about each line that ends with `# wrong`, and about nothing else.
"""

from collections.abc import AsyncGenerator, AsyncIterator
import contextlib
from typing import Annotated, Protocol, assert_type, override

from phobos import cache
from phobos import chat
from phobos import commands
from phobos import endpoint
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import hooks
from phobos import interactions
from phobos import listeners
from phobos import models
from phobos import options
from phobos import permissions
from phobos import restful
from phobos import sharding
from phobos import shared

type Context = interactions.Context


class Database:
    """A shared value."""

    coins = 5


class Roll(commands.Command):
    """Options as class attributes."""

    description = "Roll a die"
    sides = options.integer("How many sides", default=6, min_value=2)
    bonus = options.integer("What to add", default=None)
    factor = options.number("A factor")
    title = options.string("A name", max_length=20)
    note = options.string("A note", default=None)
    loud = options.boolean("Whether to shout", default=False)
    member = options.user("Who")
    channel = options.channel("Where")
    role = options.role("Which", default=None)
    file = options.attachment("What", default=None)

    @override
    async def run(self, context: interactions.Context) -> None:
        """Uses the values."""
        await context.respond("Done", private=True)
        await context.respond(6)  # wrong
        await context.respond("Done", privat=True)  # wrong
        await context.respond("Done", True)  # wrong
        assert_type(self.sides, int)
        assert_type(self.bonus, int | None)
        assert_type(self.factor, float)
        assert_type(self.title, str)
        assert_type(self.note, str | None)
        assert_type(self.loud, bool)
        assert_type(self.member, options.UserId)
        assert_type(self.channel, options.ChannelId)
        assert_type(self.role, options.RoleId | None)
        assert_type(self.file, models.Attachment | None)
        self.sides.upper()  # wrong


assert_type(Roll.sides, options.Option[int])
options.integer("How many sides", min_valeu=2)  # wrong
options.integer("How many sides", default="6")  # wrong
options.string("A name", choices=[1, 2])  # wrong

dispatcher = listeners.Dispatcher()


@dispatcher.listen(events.MessageCreate)
async def by_type(event: events.MessageCreate) -> None:
    """The right event."""
    text = event.contnt  # wrong
    del text


@dispatcher.listen(events.MessageCreate)
async def wider(event: events.MessageEvent) -> None:
    """A group receives every event below it."""


@dispatcher.listen(events.MessageCreate)  # wrong
async def other_event(event: events.MessageDelete) -> None:
    """The decorator and the function name different events."""


@dispatcher.listen
async def by_annotation(
    event: events.MessageCreate,
    database: shared.Shared[Database],
    sides: Annotated[int, options.integer("How many sides")] = 6,
) -> None:
    """A shared value is an ordinary object."""
    assert_type(database, Database)
    assert_type(database.coins, int)
    assert_type(sides, int)


@dispatcher.listen  # wrong
async def no_event(event: int) -> None:
    """The annotation is no event."""


@dispatcher.listen(events.MessageCreate)  # wrong
def not_async(event: events.MessageCreate) -> None:
    """This has no `async`."""


class Greeter(listeners.Listener):
    """Marked methods."""

    @listeners.listen(events.MessageCreate)
    async def greet(self, event: events.MessageCreate) -> None:
        """The right event."""

    @listeners.listen
    async def count(
        self, event: events.MessageCreate, database: shared.Shared[Database]
    ) -> None:
        """The annotation decides."""

    @listeners.listen(events.MessageCreate)  # wrong
    async def other(self, event: events.MessageDelete) -> None:
        """The decorator and the method name different events."""


class Louder(Greeter):
    """Replaces one handler."""

    @override
    async def greet(self, event: events.MessageCreate) -> None:
        """The same parameters."""


@listeners.listen(events.MessageCreate)  # wrong
async def free(event: events.MessageCreate) -> None:
    """The marker is only for methods."""


class OnMessage(listeners.EventHandler[events.MessageCreate]):
    """One class for one event."""

    event_type = events.MessageCreate

    @override
    async def handle(self, event: events.MessageCreate) -> None:
        """The right event."""


class OnOther(listeners.EventHandler[events.MessageCreate]):
    """The two event types differ."""

    event_type = events.MessageDelete  # wrong

    @override
    async def handle(self, event: events.MessageCreate) -> None:
        """The right event."""


async def use(event: events.MessageCreate, database: Database) -> None:
    """Calls everything the way a user does."""
    await by_type(event)
    await by_annotation(event, database)
    await Louder().greet(event)
    await Louder().count(event, database=database)
    await Louder().greet(database)  # wrong

    answer = await dispatcher.wait_for(
        events.MessageCreate, lambda event: event.content == "yes", seconds=30
    )
    assert_type(answer, events.MessageCreate)
    with dispatcher.stream(events.MessageEvent) as messages:
        async for message in messages:
            assert_type(message, events.MessageEvent)
    async for message in dispatcher.stream(events.MessageEvent):  # wrong
        del message

    dispatcher.subscribe(events.MessageCreate, Louder().count)
    dispatcher.subscribe(events.MessageDelete, by_type)  # wrong
    dispatcher.add_listener(OnMessage())
    dispatcher.add_listener(Greeter)  # wrong


@contextlib.asynccontextmanager
async def open_database() -> AsyncGenerator[Database]:
    """Opens a new one for each call."""
    yield Database()


dispatcher.shared.put(Database, Database())
dispatcher.shared.put_opener(Database, open_database)
dispatcher.shared.put_opener(Database, Database)  # wrong


class Forgotten(commands.Command):
    """A command that does nothing."""

    name = "forgotten"


class Wave(commands.UserCommand):
    """A right click on a person."""

    @override
    async def run(
        self, context: interactions.Context, target: models.User, /
    ) -> None:
        """The right target."""


class WaveAtText(commands.UserCommand):
    """The target is wrong."""

    @override
    async def run(self, _: Context, role: models.Role, /) -> None:  # wrong
        """People click on people here."""


class OnePrefix(chat.ChatReader):
    """A prefix for each server."""

    @override
    async def prefix_for(self, event: events.MessageCreate) -> str:
        """Waits for a database."""
        return "!" if event.guild_id is None else "?"


class NotAsync(chat.ChatReader):
    """This has no `async`."""

    @override
    def prefix_for(self, event: events.MessageCreate) -> str:  # wrong
        """Phobos could not wait for it."""
        return "?"


async def everybody(context: interactions.Context) -> None:
    """A check that refuses nobody."""


def lazy(context: interactions.Context) -> None:
    """This has no `async`."""


@hooks.hook
async def timed(context: interactions.Context) -> AsyncGenerator[None]:
    """A hook."""
    yield


@hooks.hook  # wrong
async def no_yield(context: interactions.Context) -> None:
    """This has no `yield`."""


def use_chat(
    registry: commands.CommandRegistry, rest: restful.RESTClient
) -> None:
    """Reads commands from chat messages."""
    chat.ChatReader(registry, rest)
    chat.ChatReader(registry, rest, prefix="!")
    dispatcher.add_listener(OnePrefix(registry, rest, prefix=["!", "?"]))
    chat.ChatReader(registry, rest, "!")  # wrong
    chat.ChatReader(registry, rest, prefix=None)  # wrong
    chat.ChatReader(rest, registry)  # wrong


async def use_endpoint(key: str, registry: commands.CommandRegistry) -> None:
    """Takes a request the way a web server does."""
    async with endpoint.InteractionEndpoint(key, registry.handle) as door:
        status, body = await door.handle(b"{}", "signature", "timestamp")
        await door.handle(b"{}", None, None)
        await door.handle("{}", "signature", "timestamp")  # wrong
        assert_type(status, int)
        assert_type(body, bytes)
    endpoint.InteractionEndpoint(key, use)  # wrong
    endpoint.InteractionEndpoint(key, by_type)  # wrong
    endpoint.InteractionEndpoint(key, registry)  # wrong
    endpoint.InteractionEndpoint(key, no_answer)  # wrong


def no_answer(event: events.InteractionCreate) -> None:
    """This has no `async`."""


async def use_commands(rest: restful.RESTClient) -> None:
    """Adds commands the way a user does."""
    registry = commands.CommandRegistry(rest)
    settings = commands.CommandSettings(aliases=["dice"])

    @registry.command(**settings)
    async def roll(
        context: interactions.Context,
        database: shared.Shared[Database],
        sides: Annotated[int, commands.integer("How many sides")] = 6,
    ) -> None:
        """Roll a die."""
        assert_type(sides, int)
        assert_type(database, Database)

    assert_type(roll, commands.FunctionCommand)

    @roll.handles_errors
    async def explain(context: interactions.Context, error: Exception) -> None:
        """Gets the errors."""

    @roll.suggests
    async def suggest(option: str, text: str) -> list[int]:
        """Suggests numbers."""
        return [6]

    @roll.suggests  # wrong
    async def nothing(option: str, text: str) -> None:
        """Suggests nothing."""

    @roll.handles_errors  # wrong
    async def half(context: interactions.Context) -> None:
        """Gets no error."""

    @registry.command()  # wrong
    def not_async(context: interactions.Context) -> None:
        """This has no `async`."""

    @registry.user_command("Wave")
    async def wave(context: interactions.Context, person: models.User) -> None:
        """The right target."""

    assert_type(wave, commands.FunctionUserCommand)
    wave.handles_errors(explain)

    @registry.user_command("Wave")  # wrong
    async def bad(context: interactions.Context, person: models.Role) -> None:
        """The wrong target."""

    registry.add(Roll())
    registry.add(Wave())
    registry.add(commands.Group("music", "Music", [Roll()], hooks=[timed]))
    registry.add(Roll)  # wrong
    registry.add(everybody)  # wrong
    registry.add(Forgotten())  # wrong

    make = commands.command
    make("roll", "Roll", aliases=["dice"], checks=[hooks.guild_only])
    make("roll", "Roll", aliasses=["dice"])  # wrong
    make("roll", "Roll", ephemeral="yes")  # wrong
    make("roll", "Roll", checks=[lazy])  # wrong
    make("roll", "Roll", checks=[timed])  # wrong
    make("roll", "Roll", hooks=[everybody])  # wrong
    make("roll", "Roll", hooks=[hooks.Cooldown(1, seconds=5)])  # wrong
    make("roll", "Roll", options={"sides": int})  # wrong
    commands.user_command("Wave", aliases=["w"])  # wrong
    commands.Group("music", "Music", check=[everybody])  # wrong

    hooks.Cooldown(3, seconds=60, by=hooks.by_server)
    hooks.Cooldown(3)  # wrong
    hooks.Cooldown(3, 60)  # wrong
    hooks.Needs(permissions.Permissions.BAN_MEMBERS)
    hooks.Needs("BAN_MEMBERS")  # wrong
    raise errors.CheckFailedError("No.")


memory = cache.Cache(members=True)
assert_type(memory.guilds[1].name, str)
assert_type(memory.members[1][2].nick, str | None)
memory.guilds[1] = memory.guilds[2]  # wrong
dispatcher.add_listener(memory)


class Gateway(Protocol):
    """What a bot needs from its connection."""

    @property
    def dropped(self) -> int:
        """How many events were lost."""
        ...

    def __aiter__(self) -> AsyncIterator[events.Event]:
        """Yields the events."""
        ...

    async def update_voice_state(
        self,
        guild_id: int,
        channel_id: int | None,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> None:
        """Joins a voice channel."""
        ...


def take_either(
    one: gateway.GatewayClient, many: sharding.ShardedGateway
) -> list[Gateway]:
    """A bot works with one connection and with many."""
    return [one, many]
