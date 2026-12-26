"""Right and wrong code for the type checkers.

`test_typing.py` runs mypy and pyright on this file. They must complain
about each line that ends with `# wrong`, and about nothing else.
"""

from collections.abc import AsyncGenerator, AsyncIterator, Sequence
import contextlib
import datetime
import tempfile
from typing import Annotated, Protocol, assert_type, override

from phobos import bot
from phobos import cache
from phobos import chat
from phobos import commands
from phobos import components
from phobos import endpoint
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import hooks
from phobos import intents
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import options
from phobos import permissions
from phobos import plugins
from phobos import restful
from phobos import settings
from phobos import sharding
from phobos import shared
from phobos import tasks
from phobos import testing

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
    friend = options.member("Who else")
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
        assert_type(self.friend, models.Member)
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
    async with endpoint.WebhookEventEndpoint(key, dispatcher) as events_door:
        assert_type(await events_door.handle(b"", "", ""), tuple[int, bytes])
    endpoint.WebhookEventEndpoint(key, any_event)
    endpoint.WebhookEventEndpoint(key, registry.handle)  # wrong
    endpoint.WebhookEventEndpoint(key, takes_nothing)  # wrong


async def any_event(event: events.Event) -> None:
    """Gets everything that Discord sends to a web server."""


async def takes_nothing() -> None:
    """This takes no event."""


def no_answer(event: events.InteractionCreate) -> None:
    """This has no `async`."""


async def use_calls(rest: restful.RESTClient) -> None:
    """Every call knows its options."""
    assert_type(await rest.get_channel(5), models.Channel)
    assert_type(await rest.get_guild_roles(1), list[models.Role])
    await rest.create_guild_ban(1, 6, delete_message_seconds=60)
    await rest.create_guild_ban(1, 6, delete_message_seconds=None)  # wrong
    await rest.create_guild_ban(1, 6, delete_seconds=60)  # wrong
    await rest.create_guild_ban(1, 6, "spam")  # wrong
    await rest.create_guild_ban(1)  # wrong
    await rest.modify_guild_member(1, 6, nick=None, roles=[8])
    await rest.modify_guild_member(1, 6, nick=5)  # wrong
    await rest.modify_guild_member(1, 6, roles=8)  # wrong
    await rest.create_guild_channel(1, name="x", type=0)  # wrong
    await rest.create_guild_channel(1)  # wrong
    see = permissions.Permissions.VIEW_CHANNEL
    secret = [
        models.PermissionOverwrite.for_role(1, deny=see),
        models.PermissionOverwrite.for_member(6, allow=see),
    ]
    await rest.create_guild_channel(1, name="x", permission_overwrites=secret)
    await rest.search_threads(5, sort_order="asc")
    await rest.search_threads(5, sort_order="up")  # wrong
    await rest.modify_current_user(avatar="cat.png")  # wrong
    await rest.delete_guild_scheduled_event(1, 7, reason="late")  # wrong
    await rest.start_thread_without_message(5, name="x", content="x")  # wrong
    now = datetime.datetime.now(datetime.UTC)
    await rest.send(5, "", stickers=[7], tts=True)
    await rest.send(5, "", stickers=7)  # wrong
    async for message in rest.history(5, before=now, after=6, most=10):
        assert_type(message, models.Message)
    rest.history(5, before="now")  # wrong
    rest.history(5, 6)  # wrong
    assert_type(await rest.messages_around(5, 6), list[models.Message])
    assert_type(models.Snowflake.from_time(now), models.Snowflake)
    async for ban in rest.guild_bans(1, most=10):
        assert_type(ban, models.Ban)
    async for _ in rest.get_guild_bans(1):  # wrong
        pass
    found = await rest.search_guild_messages(1, content="cat")
    for _ in found.messages:  # wrong
        pass
    if isinstance(found, models.MessageSearchResults):
        assert_type(found.total_results, int)


async def use_models(
    guild: models.Guild,
    member: models.Member,
    channel: models.Channel,
    message: events.MessageCreate,
) -> None:
    """Every object from Discord has methods."""
    role = await guild.create_role(name="Mods", hoist=True, reason="More help")
    assert_type(role, models.Role)
    await member.add_role(role)
    await member.add_role(5, reason="More help")
    await member.ban(reason="spam", delete_message_seconds=3600)
    await channel.send(layouts.Message(content="hi"))
    async for old in channel.history(most=100):
        assert_type(old, models.Message)
    assert_type(await message.reply("hi"), models.Message)
    assert_type(role.guild_id, models.Snowflake | None)
    assert_type(member.user_id, models.Snowflake)
    assert_type(await message.fetch_guild(), models.Guild)
    await guild.create_role(nam="x")  # wrong
    await guild.create_role("x")  # wrong
    await guild.create_role(hoist="yes")  # wrong
    await guild.ban(member, delete_message_seconds=None)  # wrong
    await guild.ban(role)  # wrong
    await guild.crate_role(name="x")  # wrong
    await member.add_role("Mods")  # wrong
    await member.ban("spam")  # wrong
    await member.timeout(3600)  # wrong
    await channel.send(6)  # wrong
    await channel.send(embeds=[])  # wrong
    async for _ in channel.fetch_message(5):  # wrong
        pass
    message.guild_id = member.guild_id  # wrong


def use_connect(rest: restful.RESTClient, database: Database) -> None:
    """Any client with the right calls can stand behind an object."""
    calls: models.ModelCalls = rest
    role = models.connect(models.Role(id=models.Snowflake(5)), rest)
    assert_type(role, models.Role)
    assert_type(models.replace(role, name="x"), models.Role)
    models.connect(role, calls, guild_id=1)
    models.connect(role, rest, 1)  # wrong
    models.connect([role], rest)  # wrong
    models.connect(role, database)  # wrong
    models.decode(b"{}", models.Role, client=database)  # wrong
    gateway.GatewayClient("x", intents=intents.UNPRIVILEGED, rest=rest)
    gateway.GatewayClient("x", intents=intents.UNPRIVILEGED, rest="x")  # wrong


async def use_webhook(url: str) -> None:
    """Does everything with nothing but a URL."""
    async with restful.WebhookClient(url) as hook:
        sent = await hook.send("x", thread_name="Plans", applied_tags=[7])
        assert_type(await hook.get_message(sent.id), models.Message)
        await hook.edit_message(sent.id, "y", thread_id=sent.channel_id)
        await hook.edit_message(sent.id)  # wrong
        await hook.delete_message(sent.id, 5)  # wrong
        assert_type(await hook.get_webhook(), models.Webhook)
        await hook.modify_webhook(name="Builds", avatar=None)
        await hook.modify_webhook(name=None)  # wrong
        await hook.modify_webhook(channel_id=5)  # wrong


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


class Target(models.Model, frozen=True, kw_only=True):
    """What a button carries."""

    user_id: models.Snowflake


TARGET = Target(user_id=models.Snowflake(1))


class Explain(components.Button[Target]):
    """Opens a form."""

    name = "explain"
    label = "Explain"
    state_type = Target

    @override
    async def click(self, context: Context, state: Target) -> None:
        """Uses the state."""
        assert_type(state.user_id, models.Snowflake)
        await context.open_form(Reason.build(state))
        await context.open_form(Reason)  # wrong
        await context.open_form(Explain.build(state))  # wrong


class OtherState(components.Button[Target]):
    """The two places must agree."""

    state_type = components.Empty  # wrong

    @override
    async def click(self, context: Context, state: Roll) -> None:  # wrong
        """Takes another state."""


class Color(components.Menu[Target]):
    """Asks for a colour."""

    choices = ("Red", "Blue")
    kind = components.MenuKind.TEXT
    state_type = Target

    @override
    async def pick(
        self, context: Context, state: Target, values: Sequence[str]
    ) -> None:
        """Uses what someone picked."""
        assert_type(self.users[0], models.User)
        assert_type(self.channels[0].name, str | None)


class Reason(components.Form[Target]):
    """Asks for text."""

    title = "Why?"
    state_type = Target
    why = components.TextField("Why?", long=True)
    color = components.ChoiceField("Colour", choices=["Red"], required=False)
    sure = components.CheckField("Sure?")
    files = components.FileField("Files", max_files=2)
    wrong = components.TextField("Why?", True)  # wrong
    open = components.ChoiceField("Colour")  # wrong

    @override
    async def submit(self, context: Context, state: Target) -> None:
        """Uses what someone entered."""
        assert_type(self.why, str)
        assert_type(self.color, str)
        assert_type(self.sure, bool)
        assert_type(self.files, Sequence[models.Attachment])
        assert_type(Reason.why, components.TextField)


class Book(components.Pages):
    """Pages."""

    name = "book"

    @override
    async def count(self) -> int:
        """Returns one."""
        return 1

    @override
    async def show(self, number: int) -> int:  # wrong
        """Returns no page."""
        return number


Explain.build(components.Empty())  # wrong
Color.build(TARGET, choices=["a"])
Color.build(TARGET, choices=[1])  # wrong


@components.button("again", "Again", Target)
async def again(
    context: Context, state: Target, database: shared.Shared[Database]
) -> None:
    """Asks for its state, and for a shared value."""


@components.button("empty", "Empty", components.Empty)  # wrong
async def another_state(context: Context, state: Target) -> None:
    """The decorator promises another state."""


@components.button("sync", "Sync", Target)  # wrong
def not_async_button(context: Context, state: Target) -> None:
    """This has no `async`."""


@components.button("x", "X", Target, check=[hooks.guild_only])  # wrong
async def typo(context: Context, state: Target) -> None:
    """There is only `checks`."""


@components.form(
    "why", "Why?", Target, fields={"why": components.TextField("Why?")}
)
async def why(context: Context, state: Target, why: str) -> None:
    """Takes the answer."""


assert_type(again.build(TARGET), models.Button)
again.build(components.Empty())  # wrong
why.build(components.Empty())  # wrong


def register(rest: restful.RESTClient) -> None:
    """Adds every kind of component."""
    clicks = components.ComponentRegistry(rest, checks=[hooks.guild_only])
    clicks.add(Explain())
    clicks.add(again, checks=[hooks.guild_only])
    clicks.add(why)
    clicks.add(Explain)  # wrong
    clicks.add(Roll())  # wrong
    components.ComponentRegistry(rest, check=[hooks.guild_only])  # wrong


HOUR = datetime.timedelta(hours=1)


@tasks.every(HOUR)
async def tidy() -> None:
    """Needs nothing."""


@tasks.every(HOUR)  # wrong
def not_async_timer() -> None:
    """This has no `async`."""


@tasks.every(HOUR)  # wrong
async def two_values(first: int, second: int) -> None:
    """Nobody can fill them in."""


class Reports:
    """Marked methods stay methods."""

    @tasks.daily(datetime.time(9, tzinfo=datetime.UTC))
    async def good_morning(self) -> int:
        """Returns something, which nobody reads."""
        return 5


async def use_timers() -> None:
    """Calls marked functions like others."""
    await tidy()
    assert_type(await Reports().good_morning(), int)
    await Reports().good_morning(5)  # wrong
    tasks.Timer(tasks.Every(HOUR), Reports().good_morning)
    tasks.Timer(tasks.Every(HOUR), Reports.good_morning)  # wrong
    tasks.every(3600)  # wrong


class Config(models.Model, frozen=True, kw_only=True):
    """The settings of a bot."""

    token: models.Secret


config = settings.load("bot.toml", Config)
assert_type(config, Config)
token = config.tokken  # wrong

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


fun = plugins.Plugin("fun", needs=["database"], checks=[everybody])
plugins.Plugin(needs=["database"], hooks=[timed], is_enabled=bool)
plugins.Plugin("fun", need=["database"])  # wrong
plugins.Plugin("fun", ["database"])  # wrong
plugins.Plugin("fun", checks=[timed])  # wrong
plugins.Plugin("fun", is_enabled=str)  # wrong


@fun.when_loaded
async def prepare(scope: plugins.Scope) -> None:
    """Opens what the plugin needs, and closes it at the end."""
    assert_type(await scope.enter(open_database()), Database)
    assert_type(await scope.enter(tempfile.TemporaryDirectory()), str)
    await scope.enter(Database())  # wrong
    await scope.enter(open_database)  # wrong

    async def count() -> int:
        """A job."""
        return 5

    assert_type(await scope.spawn(count()), int)
    scope.spawn(count)  # wrong
    scope.subscribe(events.MessageCreate, by_type)
    scope.subscribe(events.MessageDelete, by_type)  # wrong
    scope.add(Roll())
    scope.add(Roll)  # wrong


@fun.when_loaded  # wrong
def not_async_either(scope: plugins.Scope) -> None:
    """This has no `async`."""


@fun.listen(events.MessageCreate)
async def hear(
    event: events.MessageCreate, database: shared.Shared[Database]
) -> None:
    """The right event."""


@fun.listen(events.MessageCreate)  # wrong
async def hear_other(event: events.MessageDelete) -> None:
    """The decorator and the function name different events."""


@fun.command(aliases=["d"])
async def throw(
    context: interactions.Context,
    sides: Annotated[int, commands.integer("How many sides")] = 6,
) -> None:
    """Roll a die."""


@fun.command(aliasses=["d"])  # wrong
async def throw_wrong(context: interactions.Context) -> None:
    """A typing mistake in the settings."""


@fun.button("more", "More", Target)
async def more(context: interactions.Context, state: Target) -> None:
    """The right state."""


@fun.button("more", "More", Target)  # wrong
async def more_wrong(context: interactions.Context, state: Database) -> None:
    """The wrong state."""


@fun.form("say", "Say", Target, fields={"text": components.TextField("What")})
async def say(context: interactions.Context, state: Target, text: str) -> None:
    """The right state."""


@fun.every(HOUR)
async def tick() -> int:
    """Returns something, which nobody reads."""
    return 5


@fun.daily(datetime.time(9, tzinfo=datetime.UTC))
async def morning() -> None:
    """Once a day."""


@fun.every(HOUR)  # wrong
async def with_parameter(number: int) -> None:
    """Phobos has nothing to give."""


class Reading(plugins.Plugin):
    """A plugin as a class."""

    name = "reading"
    needs = ("fun",)
    checks = (hooks.guild_only,)
    hooks = (timed,)

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        """Opens a database."""
        self.database = await scope.enter(open_database())
        assert_type(self.database, Database)

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [Roll(), throw]

    @override
    def provide_components(self) -> Sequence[components.Component]:
        return [Explain(), Explain]  # wrong

    @override
    def is_enabled(self, guild_id: int) -> str:  # wrong
        """Answers with a text."""
        return "yes"

    @override
    def save(self) -> dict[str, int]:
        """Any type is right."""
        return {"coins": 5}

    @override
    def restore(self, state: dict[str, int]) -> None:
        """Names the type itself."""


async def use_plugins(app: object, database: Database) -> None:
    """Calls everything the way a user does."""
    await prepare(5)  # wrong
    await hear(events.MessageCreate, database)  # wrong
    assert_type(await tick(), int)
    assert_type(throw, commands.FunctionCommand)
    more.build(TARGET)
    more.build(components.Empty())  # wrong
    say.build(TARGET)

    async with plugins.PluginManager(app, dispatcher=dispatcher) as manager:
        await manager.load(fun)
        await manager.load(Reading())
        await manager.load(Reading)  # wrong
        assert_type(await manager.reload("fun"), plugins.Plugin)
        assert_type(await manager.load_file("a.b"), plugins.Plugin)
        assert_type(await manager.load_folder("a"), list[plugins.Plugin])
        await manager.unload("fun")
        manager.loaded["fun"] = fun  # wrong
    plugins.PluginManager(app, dispatcher)  # wrong
    plugins.PluginManager(dispatcher=use_plugins)  # wrong


app = bot.Bot("token", intents=intents.UNPRIVILEGED, prefix="!")
bot.Bot(models.Secret("token"), hooks=[timed], checks=[hooks.guild_only])
bot.Bot("token", prefix=("!", "?"), upload_commands=False)
bot.Bot("token", intents.UNPRIVILEGED)  # wrong
bot.Bot("token", intents=33280)  # wrong
bot.Bot("token", hooks=timed)  # wrong
bot.Bot("token", gateway_client="gateway")  # wrong
bot.Bot()  # wrong


@app.listen()
async def bot_hears(event: events.MessageCreate) -> None:
    """The brackets change nothing about the types."""
    assert_type(app.me, models.User)
    assert_type(app.me in event.mentions, bool)
    if app.me in event.mentions:
        await event.respond("Pong!")
    await app.rest.send_message(event.channel_id, "Pong!")
    await app.rest.send_mesage(event.channel_id, "Pong!")  # wrong


@app.listen()  # wrong
async def bot_hears_nothing(event: str) -> None:
    """A text is no event."""


@app.command()
async def bot_command(context: interactions.Context) -> None:
    """Works like the one of a plugin."""
    guild = await context.fetch_guild()
    await guild.create_role(name="Mods")
    assert_type(context.member, models.Member | None)


@app.command  # wrong
async def bot_command_without_brackets(context: interactions.Context) -> None:
    """The brackets are missing."""


@app.user_command  # wrong
async def click(context: interactions.Context, user: models.User) -> None:
    """The name is missing."""


@app.handles_errors
async def bot_error(context: interactions.Context, error: Exception) -> None:
    """Gets every error."""


@app.handles_errors  # wrong
async def bot_error_wrong(context: interactions.Context, error: int) -> None:
    """An error is no number."""


async def use_bot(database: Database) -> None:
    """Calls everything the way a user does."""
    app.share(Database, database)
    app.share("Database", database)  # wrong
    app.add(Roll())
    app.add(Roll)  # wrong
    app.add_listener(cache.Cache())
    app.me = database  # wrong
    assert_type(app.gateway, bot.Gateway)
    await app.upload_commands()
    await app.start()
    await app.start(lambda: app.plugins.load_folder("my_bot.plugins"))
    await app.start(app.plugins.load_folder("my_bot.plugins"))  # wrong
    app.run()
    app.run(lambda: 5)  # wrong
    await bot_hears(events.MessageDelete)  # wrong


async def use_testing(database: Database) -> None:
    """Tests a command the way a user does."""
    allowed = permissions.Permissions.BAN_MEMBERS
    context = testing.FakeContext(allowed=allowed, shared={Database: database})
    answers = await testing.run(Roll(), context, sides=6)
    assert_type(answers, list[testing.Answer])
    assert_type(answers[0].content, str)
    assert_type(await testing.say("!roll", Roll(), throw), list[str])
    dispatcher.dispatch(testing.message("hi"))
    assert_type(context.rest.calls, list[testing.Call])
    assert_type(context.rest.connect(models.Member()), models.Member)
    assert_type(context.rest.connect([models.Member()]), list[models.Member])
    context.rest.answers["create_guild_role"] = models.Role(
        id=models.Snowflake(5)
    )
    await testing.run(Roll)  # wrong
    await testing.run("roll")  # wrong
    await testing.say(Roll())  # wrong
    testing.FakeContext(allowed=8)  # wrong
