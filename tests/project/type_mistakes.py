"""Right and wrong code for the type checkers.

`test_typing.py` runs mypy and pyright on this file. They must complain
about each line that ends with `# wrong`, and about nothing else.
"""

from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Sequence,
)
import contextlib
import datetime
import io
import tempfile
from typing import Annotated, Protocol, assert_type, override

from phobos import audio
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
from phobos import markdown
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
from phobos import voice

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


class Limited(commands.Command):
    """Whole objects, times and limits as class attributes."""

    description = "Show something"
    needs = permissions.Permissions.BAN_MEMBERS
    guild_only = True
    who = options.whole_user("Who")
    where = options.whole_channel(
        "Where", channel_types=[models.ChannelType.GUILD_TEXT]
    )
    what = options.whole_role("What", default=None)
    room = options.channel(channel_types=[models.ChannelType.GUILD_VOICE])
    since = options.duration("How long", default=datetime.timedelta())
    pause = options.duration(default=None, max_value=datetime.timedelta(1))
    code = options.string(min_length=3, autocomplete=True)
    image = options.attachment(file_types=["image"])

    @override
    async def suggest_for(
        self, context: interactions.Context, option: str, text: str
    ) -> list[str]:
        """Knows who types."""
        return [context.user.username]

    @override
    async def run(self, context: interactions.Context) -> None:
        """Uses the values."""
        assert_type(self.who, models.User)
        assert_type(self.where, models.Channel)
        assert_type(self.what, models.Role | None)
        assert_type(self.room, options.ChannelId)
        assert_type(self.since, datetime.timedelta)
        assert_type(self.pause, datetime.timedelta | None)
        assert_type(self.image, models.Attachment)


class Unlimited(commands.Command):
    """Only permissions and plain switches."""

    needs = (permissions.Permissions.BAN_MEMBERS,)  # wrong
    guild_only = "yes"  # wrong


options.string("A name", min_length="3")  # wrong
options.duration(default="10m")  # wrong
options.duration(max_value=60)  # wrong
options.channel(channel_types=["text"])  # wrong
options.channel(channel_types=models.ChannelType.GUILD_TEXT)  # wrong
options.attachment(file_types=5)  # wrong
hooks.Needs([permissions.Permissions.BAN_MEMBERS])  # wrong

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
    await member.ban(delete_message_seconds=datetime.timedelta(days=1))
    await guild.ban(member, delete_message_seconds=datetime.timedelta(hours=1))
    await member.ban(delete_message_seconds="1d")  # wrong
    await member.timeout(600)  # wrong
    assert_type(member == message.author, bool)
    assert_type(role in member.roles, bool)
    assert_type(models.PartialEmoji(name="👍") == "👍", bool)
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
    await channel.send(embeds=[])
    await channel.send(embed=5)  # wrong
    await message.edit(embeds=[])  # wrong
    async for _ in channel.fetch_message(5):  # wrong
        pass
    message.guild_id = member.guild_id  # wrong


def use_checks() -> None:
    """The ready checks."""
    ban = permissions.Permissions.BAN_MEMBERS
    ready: list[hooks.Check] = [hooks.HasRole(5, 6), hooks.OnlyFor(7)]
    commands.command("roll", "Roll", checks=[*ready, hooks.BotNeeds(ban)])
    commands.command("roll", "Roll", checks=[hooks.HasRole])  # wrong
    hooks.BotNeeds("BAN_MEMBERS")  # wrong
    hooks.HasRole([5, 6])  # wrong
    hooks.HasRole("5")  # wrong
    hooks.OnlyFor("ada")  # wrong


def use_ranks(
    guild: models.Guild,
    member: models.Member,
    role: models.Role,
    user: models.User,
) -> None:
    """A server knows who stands above whom."""
    assert_type(guild.find_roles(member), list[models.Role])
    assert_type(guild.outranks(member, member), bool)
    assert_type(guild.outranks(member, role), bool)
    assert_type(guild.find_permissions(member), permissions.Permissions)
    guild.find_roles(user)  # wrong
    guild.outranks(role, member)  # wrong
    guild.outranks(member, user)  # wrong
    guild.outranks(member, 5)  # wrong
    guild.find_permissions(user)  # wrong


async def use_answers(
    context: interactions.Context,
    member: models.Member,
    role: models.Role,
    card: layouts.Embed,
) -> None:
    """An answer can change, and the context knows where it is."""
    answer = await context.respond("Working ...", private=True)
    assert_type(answer, interactions.Answer)
    await answer.edit("Finished.", embeds=[card], mentions=layouts.Mentions())
    await answer.edit(card)
    assert_type(await answer.fetch_message(), models.Message)
    await answer.delete()
    await context.delete()
    assert_type(await context.fetch_channel(), models.Channel)
    own = await context.fetch_own_permissions()
    assert_type(own, permissions.Permissions)
    assert_type(context.message, models.Message | None)
    assert_type(context.locale, models.Locale | None)
    await context.check_rank(member)
    await context.check_rank(role)
    await answer.edit(6)  # wrong
    await answer.edit("Finished.", private=True)  # wrong
    await answer.edit("Finished.", embed=card)  # wrong
    await answer.edit()  # wrong
    await answer.react("x")  # wrong
    await context.check_rank(member.user_id)  # wrong
    await context.check_rank()  # wrong


class OldContext(chat.ChatContext):
    """It was right before `respond` returned something, and it still is."""

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        """Writes no reply."""


async def use_messages(
    context: interactions.Context,
    channel: models.Channel,
    message: models.Message,
    user: models.User,
    rest: restful.RESTClient,
) -> None:
    """Every call that takes a text takes the same words."""
    card = layouts.Embed("Mars", "It is red.", color=layouts.Color.RED)
    file = layouts.File.from_path("map.png", spoiler=True)
    poll = layouts.Poll("Where?", ["Here", "There"])
    yes = models.Button(custom_id="yes", label="Yes")
    site = layouts.link("Site", "https://example.com")
    parts: models.MessageParts = {"embeds": [card], "files": [file]}
    await context.respond("Hi", private=True, components=[yes, site])
    await context.respond("Hi", private=True, **parts)
    await context.respond(card, poll=poll, silent=True, previews=True)
    await context.update("Hi", mentions=layouts.Mentions(users=False))
    await channel.send(card, tts=True, **parts)
    await channel.create_post("Plans", card, reason="x", **parts)
    await message.reply("Hi", embeds=[card])
    await message.edit(layouts.Message("Hi"), files=(file,))
    await user.send(card, embeds=[card, card])
    await rest.send_message(5, card, reply_to=6, silent=True)
    await rest.edit_answer(5, models.Secret("x"), card, poll=None)
    assert_type(layouts.join(card, **parts), layouts.Message)
    layouts.layout("Hi", layouts.box("In a box"), site)
    await context.respond("Hi", embed=card)  # wrong
    await context.respond("Hi", embeds=card)  # wrong
    await context.respond("Hi", embeds=[file])  # wrong
    await context.respond("Hi", silent="yes")  # wrong
    await context.respond("Hi", [card])  # wrong
    await context.respond(file)  # wrong
    await context.update("Hi", private=True)  # wrong
    await channel.send("Hi", embeds=[models.Embed(title="x")])  # wrong
    await channel.send("Hi", file=file)  # wrong
    await message.edit("Hi", tts=True)  # wrong
    await user.send("Hi", stickers=[5])  # wrong
    await rest.send(5, "Hi", files=["map.png"])  # wrong
    layouts.join(models.Embed(title="x"))  # wrong
    layouts.Embed("Mars", "It is red.", 5)  # wrong
    layouts.Embed("Mars", color="#ff0000")  # wrong
    layouts.File("map.png", "text")  # wrong
    layouts.Message("Hi", embeds=card)  # wrong


async def use_markdown(when: datetime.datetime) -> None:
    """Writes the signs that Discord knows."""
    soon = datetime.timedelta(hours=1)
    assert_type(markdown.time(soon, "relative"), str)
    assert_type(markdown.split(markdown.escape("x")), list[str])
    style: markdown.TimeStyle = "short_date"
    markdown.time(when, style)
    markdown.link("x", "https://example.com", preview=False)
    markdown.time(when, "R")  # wrong
    markdown.time(5)  # wrong
    markdown.link("x", "https://example.com", False)  # wrong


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


def is_spam(message: models.Message) -> bool:
    """Decides about one message."""
    return "spam" in message.content


async def is_spam_later(message: models.Message) -> bool:
    """Would count as yes for every message."""
    return "spam" in message.content


async def use_places(
    guild: models.Guild,
    channel: models.Channel,
    member: models.Member,
    role: models.Role,
) -> None:
    """Does with one method what took several before."""
    speak = permissions.Permissions.SPEAK
    await channel.change_permissions(guild, allow=speak, clear=speak)
    await channel.change_permissions(role, deny=8)  # wrong
    await channel.change_permissions("Mods", deny=speak)  # wrong
    await channel.set_permissions(guild, deny=speak)
    models.PermissionOverwrite.for_role(role, allow=speak)
    models.PermissionOverwrite.for_role(guild, allow=speak)
    models.PermissionOverwrite.for_role(member)  # wrong
    models.PermissionOverwrite.for_member(role)  # wrong
    await channel.edit(parent_id=channel)
    await channel.edit(parent_id=role)  # wrong

    gone = await channel.purge(50, check=is_spam, after=5)
    assert_type(gone, list[models.Message])
    await channel.purge()  # wrong
    await channel.purge(50, check=is_spam_later)  # wrong

    async with channel.typing():
        pass
    with channel.typing():  # wrong
        pass


async def use_people_and_files(
    guild: models.Guild,
    member: models.Member,
    role: models.Role,
    attachment: models.Attachment,
    emoji: models.PartialEmoji,
) -> None:
    """Goes on with members and files."""
    await guild.create_role(color=0xE74C3C)
    await guild.create_role(color="red")  # wrong
    await role.edit(color=None)
    assert_type(member.id, models.Snowflake)
    assert_type(member.created_at, datetime.datetime)
    assert_type(emoji.created_at, datetime.datetime | None)
    assert_type(member.has_role(role), bool)
    member.has_role("Mods")  # wrong
    assert_type(await member.fetch_voice_state(), models.VoiceState | None)

    assert_type(await attachment.read(most=5), bytes)
    await attachment.save("picture.png")
    await attachment.save()  # wrong
    assert_type(await emoji.read(), bytes)
    assert_type(await app.rest.download(attachment.url), bytes)
    await app.rest.download(attachment.url, 5)  # wrong


async def use_webhook(url: str, webhook: models.Webhook) -> None:
    """Does everything with nothing but a URL."""
    restful.WebhookClient(webhook, name="Bridge")
    restful.WebhookClient(webhook.id)  # wrong
    async with restful.WebhookClient(url) as hook:
        await hook.send("x", name="Ada", avatar_url="https://x.y", silent=True)
        await hook.send("x", avatar=b"1")  # wrong
        sent = await hook.send("x", thread_name="Plans", applied_tags=[7])
        assert_type(await hook.get_message(sent.id), models.Message)
        await hook.edit_message(sent.id, "y", thread_id=sent.channel_id)
        await hook.edit_message(sent.id)  # wrong
        await hook.delete_message(sent.id, 5)  # wrong
        assert_type(await hook.get_webhook(), models.Webhook)
        await hook.modify_webhook(name="Builds", avatar=None)
        await hook.modify_webhook(name=None)  # wrong
        await hook.modify_webhook(channel_id=5)  # wrong


async def limit_commands(
    registry: commands.CommandRegistry, roll: commands.FunctionCommand
) -> None:
    """Says who may use a command, and what people can enter."""
    make = commands.command
    ban = permissions.Permissions.BAN_MEMBERS
    make("ban", "Ban", needs=ban | permissions.Permissions.KICK_MEMBERS)
    make("ban", "Ban", guild_only=True, nsfw=True)
    make("ban", "Ban", need=ban)  # wrong
    make("ban", "Ban", needs=[ban])  # wrong
    make("ban", "Ban", needs="BAN_MEMBERS")  # wrong
    make("ban", "Ban", guild_only=hooks.guild_only)  # wrong
    commands.user_command("Ban", needs=ban, guild_only=True)
    commands.Group("mod", "Mods", [Roll()], needs=ban, guild_only=True)
    commands.Group("mod", "Mods", [Roll()], needs=[ban])  # wrong
    commands.Group("mod", "Mods", [Roll()], needs=None)  # wrong
    commands.Group("mod", "Mods", [Roll()], checks=None)  # wrong

    @roll.suggests("sides")
    async def suggest_sides(
        context: interactions.Context,
        text: str,
        database: shared.Shared[Database],
    ) -> list[int]:
        """Suggests numbers to one person."""
        return [database.coins]

    @roll.suggests("sides")  # wrong
    async def other_way(text: str) -> list[int]:
        """Forgot the context."""
        return []

    await suggest_sides(testing.FakeContext(), "", Database())

    @registry.user_command("Roles")
    async def roles(
        context: interactions.Context, member: models.Member
    ) -> None:
        """A member is a target too."""

    assert_type(roles, commands.FunctionMemberCommand)
    lonely = commands.user_command("Roles")
    assert_type(lonely, commands.UserCommandMaker)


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
        assert_type(self.files, list[models.Attachment])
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


class Plain(components.Button[components.Empty]):
    """Carries nothing, so it needs no `state_type`."""

    name = "plain"
    label = "Plain"

    @override
    async def click(self, context: Context, state: components.Empty) -> None:
        """Opens a form with something in it."""
        await context.open_form(note.build(filled={"text": "Old"}))
        note.build(filled=["Old"])  # wrong


class Search(components.StatefulPages[Target]):
    """Pages about somebody."""

    name = "search"
    state_type = Target

    @override
    async def count(self, state: Target) -> int:
        """Returns one."""
        return 1

    @override
    async def show(self, number: int) -> str:  # wrong
        """Forgets the state."""
        return "x"


@components.button("bare", "Bare", emoji="x")
async def bare(context: Context, database: shared.Shared[Database]) -> None:
    """A button without a state."""


@components.form("note", "Note", fields={"text": components.TextField("Text")})
async def note(context: Context, text: str) -> None:
    """A form without a state."""


@components.menu("color", "Color", choices=["Red"], max_values=2)
async def color(context: Context, picked: Sequence[str]) -> None:
    """A menu without a state."""


@components.menu("who", "Who?", Target)
async def who(
    context: Context,
    state: Target,
    picked: Sequence[models.User],
    database: shared.Shared[Database],
) -> None:
    """A menu with a state."""


@components.menu("number", choices=["1"])  # wrong
async def number(context: Context, picked: Sequence[int]) -> None:
    """Nobody can pick a number."""


@components.menu("one", choices=["1"])  # wrong
async def one(context: Context, picked: int) -> None:
    """It is always a list."""


@components.menu("nothing", choices=["1"])  # wrong
async def nothing(context: Context) -> None:
    """Forgets the list."""


@components.menu("swapped", "Who?", Target)  # wrong
async def swapped(
    context: Context, picked: Sequence[models.User], state: Target
) -> None:
    """The state comes first."""


assert_type(Plain.build(), models.Button)
assert_type(bare.build(label="Now", disabled=True), models.Button)
assert_type(color.build(), models.SelectMenu)
bare.build(components.Empty(), only_for=5)
bare.build(TARGET)  # wrong
bare.build(only_for="5")  # wrong
bare.build(only_for=None)  # wrong
again.build()  # wrong
Explain.build()  # wrong
Explain.build(TARGET, only_for=models.User(id=TARGET.user_id, username="a"))
why.build()  # wrong
why.build(TARGET, only_for=5)  # wrong
who.build()  # wrong
who.build(TARGET, only_for=5)
color.build(choices=[models.SelectOption(label="Red", value="r"), "Blue"])


async def open_pages(context: Context) -> None:
    """Pages need their state."""
    await Search().open(context, TARGET)
    await Search().open(context)  # wrong
    await Search().open(context, components.Empty())  # wrong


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


@tasks.every(HOUR)
async def shared_values(database: shared.Shared[Database]) -> None:
    """A plugin fills it in. A type checker sees no difference."""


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
    await shared_values()  # wrong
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
assert_type(memory.voice_states[1][2].channel_id, models.Snowflake | None)
memory.guilds[1] = memory.guilds[2]  # wrong
dispatcher.add_listener(memory)
cache.Cache(True)  # wrong


def look_back(
    *,
    edited: events.MessageUpdate,
    gone: events.MessageDelete,
    many: events.MessageDeleteBulk,
    person: events.GuildMemberUpdate | events.GuildMemberRemove,
    role: events.GuildRoleDelete,
    place: events.ChannelUpdate,
    thread: events.ThreadDelete,
    call: events.VoiceStateUpdate,
    server: events.GuildDelete,
) -> None:
    """Asks the cache what was there before a change."""
    old = memory.before(gone)
    assert_type(old, events.MessageCreate | events.MessageUpdate | None)
    assert_type(
        memory.before(edited),
        events.MessageCreate | events.MessageUpdate | None,
    )
    assert_type(old.content, str)  # wrong
    texts = [each.content for each in memory.before(many)]
    assert_type(texts, list[str])
    assert_type(memory.before(person), models.Member | None)
    assert_type(memory.before(role), models.Role | None)
    assert_type(memory.before(place), models.Channel | None)
    assert_type(memory.before(thread), models.Channel | None)
    assert_type(memory.before(call), models.VoiceState | None)
    assert_type(memory.before(server), models.Guild | None)


def look_back_in_vain(
    new: events.MessageCreate,
    group: events.MessageEvent,
    joined: events.GuildMemberAdd,
    server: events.GuildCreate,
) -> None:
    """Nothing was there before these."""
    memory.before(new)  # wrong
    memory.before(group)  # wrong
    memory.before(joined)  # wrong
    memory.before(server)  # wrong
    memory.before(new.id)  # wrong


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


@fun.button("fewer", "Fewer")
async def fewer(context: interactions.Context) -> None:
    """No state."""


@fun.menu("pick", "Who?", Target)
async def pick(
    context: interactions.Context, state: Target, who: Sequence[models.User]
) -> None:
    """A menu with a state."""


@fun.menu("pick", choices=["a"])  # wrong
async def pick_wrong(context: interactions.Context, picked: str) -> None:
    """It is always a list."""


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


@fun.every(HOUR)
async def with_parameter(database: shared.Shared[Database]) -> None:
    """The plugin fills it in."""


@fun.every(HOUR)  # wrong
def with_no_async(database: shared.Shared[Database]) -> None:
    """This has no `async`."""


plugins.SharedTimer(tasks.Every(HOUR), with_parameter)
tasks.Timer(tasks.Every(HOUR), with_parameter)  # wrong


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
    more.build()  # wrong
    fewer.build()
    pick.build(TARGET)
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
bot.Bot(None)  # wrong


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
    assert_type(app.cache, cache.Cache)
    bot.Bot(cache=cache.Cache(messages=5))
    bot.Bot(cache=cache.Cache)  # wrong
    bot.Bot(cache=True)  # wrong
    app.me = database  # wrong
    assert_type(app.gateway, bot.Gateway)
    await app.upload_commands()
    await app.start()
    await app.start(lambda: app.plugins.load_folder("my_bot.plugins"))
    await app.start(app.plugins.load_folder("my_bot.plugins"))  # wrong
    app.run()
    app.run(lambda: 5)  # wrong
    await bot_hears(events.MessageDelete)  # wrong


class SilentCall:
    """What a test of a music bot writes. No real call is needed."""

    is_paused = False

    def pause(self) -> None:
        """Stops the sound."""

    def resume(self) -> None:
        """Goes on."""

    async def play(self, source: AsyncIterable[bytes]) -> None:
        """Hears everything at once."""


async def music(channel: models.Channel, state: models.VoiceState) -> None:
    """Plays sounds in a call the way a user does."""
    async with (
        app.join_call(1, channel.id, seconds=None) as call,
        voice.Player(call) as player,
    ):
        assert_type(call, voice.VoiceClient)
        assert_type(player, voice.Player)
        sound = audio.open_file("song.mp3", volume=0.5)
        assert_type(sound, audio.Sound)
        sound.volume = 1
        sound.volume = "loud"  # wrong
        player.add(sound, title="Moon")
        player.add(sound, "Moon")  # wrong
        player.add("song.mp3")  # wrong
        player.add(audio.open_file)  # wrong
        assert_type(player.now, voice.Song | None)
        assert_type(player.waiting, tuple[voice.Song, ...])
        assert_type(player.volume, float)
        player.volume = "0.5"  # wrong
        player.now = None  # wrong
        await player.wait()
        await call.play("song.mp3")  # wrong
        call.pause()
        call.is_paused = True  # wrong
    async with app.join_call(channel, self_deaf=True) as call:
        await call.play(audio.open_file(io.BytesIO(b"abc"), bitrate=64_000))
    app.join_call(channel.id)  # wrong
    app.join_call(1, channel)  # wrong
    app.join_call(1, state.channel_id)  # wrong
    voice.Player(SilentCall())
    voice.Player(app)  # wrong
    audio.open_file(b"abc")  # wrong
    audio.open_file(io.StringIO("abc"))  # wrong
    audio.open_file("song.mp3", 0.5)  # wrong


async def join_alone(
    one: gateway.GatewayClient, many: sharding.ShardedGateway
) -> None:
    """The parts of a call fit together without a bot."""
    async with voice.join(
        one, dispatcher, user_id=1, guild_id=2, channel_id=3
    ) as call:
        assert_type(call, voice.VoiceClient)
    voice.join(many, app, user_id=1, guild_id=2, channel_id=3, seconds=None)
    voice.join(one, one, user_id=1, guild_id=2, channel_id=3)  # wrong
    voice.join(one, dispatcher, user_id=1, guild_id=2)  # wrong
    voice.join(one, dispatcher, 1, 2, 3)  # wrong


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
    home = models.Guild(id=models.Snowflake(20))
    text = models.ChannelType.GUILD_TEXT
    channel = models.Channel(id=models.Snowflake(3), type=text)
    everybody = testing.FakeContext(
        bot_allowed=allowed,
        roles=[models.Role(id=models.Snowflake(5))],
        guild=home,
        channel=channel,
        message=testing.message("hi"),
        locale=models.Locale.GERMAN,
    )
    assert_type(everybody.answers[0].is_deleted, bool)
    testing.FakeContext(roles=[5])  # wrong
    testing.FakeContext(guild=20)  # wrong
    testing.FakeContext(locale="de")  # wrong


bot.Bot()
bot.Bot(presence=gateway.playing("chess", status=models.Status.IDLE))
bot.Bot(presence="chess")  # wrong
bot.Bot(intents=[intents.Intents.GUILDS])  # wrong
gateway.streaming("chess")  # wrong
gateway.saying(5)  # wrong
gateway.Presence(activity="chess")  # wrong
app.run("token")  # wrong


@app.command()
async def short_names(
    context: bot.Context,
    this: shared.Shared[bot.Bot],
    rest: shared.Shared[restful.RESTClient],
) -> None:
    """The same context, with one import."""
    assert_type(context, interactions.Context)
    assert_type(this.latency, float)
    await rest.send_message(5, "hi")


@plugins.Plugin("short").command()
async def short_names_in_a_plugin(context: plugins.Context) -> None:
    """The same again."""
    assert_type(context, interactions.Context)


@app.listen
async def when_started(event: bot.Started) -> None:
    """An event like the others."""
    assert_type(event.guild_ids, tuple[models.Snowflake, ...])
    app.latency = 5  # wrong


@app.every(minutes=5, now=True)
async def by_words() -> None:
    """Runs often."""


@tasks.every(hours=1, minutes=30)
async def marked_by_words() -> None:
    """Runs often."""


@app.every(minute=5)  # wrong
async def by_a_wrong_word() -> None:
    """Never runs."""


@tasks.every(minutes="5")  # wrong
async def by_a_text() -> None:
    """Never runs."""


songs = app.group("songs", "Music", checks=[hooks.guild_only])
assert_type(songs, commands.Group)
app.group("songs")  # wrong
app.group("songs", "Music", ephemeral=True)  # wrong


async def count() -> int:
    """A job."""
    return 5


async def use_the_life_of_a_bot(user: models.User) -> None:
    """Waits, starts and stops."""
    assert_type(await app.spawn(count(), after=5), int)
    app.spawn(count(), after=datetime.timedelta(hours=1), name="count")
    app.spawn(count)  # wrong
    app.spawn(count(), after="5")  # wrong
    app.stop()
    await app.check()
    await app.check(lambda: app.plugins.load_folder("my_bot.plugins"))
    await app.check("my_bot.plugins")  # wrong
    found = await app.wait_for(events.MessageCreate, seconds=5, author=user)
    assert_type(found, events.MessageCreate)
    await app.wait_for(
        events.MessageCreate, lambda event: event.content == "yes", seconds=5
    )
    await app.wait_for(events.MessageCreate, author=user)  # wrong
    await app.wait_for("message", seconds=5)  # wrong
    with app.stream(events.MessageCreate, channel_id=5) as messages:
        assert_type(messages, listeners.Stream[events.MessageCreate])
    with dispatcher.stream(events.MessageCreate, lambda event: True) as more:
        assert_type(await anext(more), events.MessageCreate)


def find_things(roles: Sequence[models.Role]) -> None:
    """Finds one of many."""
    assert_type(models.find(roles, name="Helper"), models.Role | None)
    models.find(5, name="Helper")  # wrong


async def use_the_client_of_a_test(context: testing.FakeContext) -> None:
    """Gives a function the client that writes down."""
    rest = context.rest.make_client(restful.RESTClient)
    assert_type(rest, restful.RESTClient)
    context.rest.make_client("RESTClient")  # wrong


async def use_a_button_in_a_test(user: models.User) -> None:
    """Clicks, picks and sends a form as a person."""
    ada = testing.FakeContext()
    answers = await testing.click(Explain(), ada, TARGET, only_for=user)
    assert_type(answers, list[testing.Answer])
    await testing.pick(Color(), None, TARGET, picked=["Red"])
    await testing.submit(Reason(), ada, TARGET, why="Why not")

    await testing.click(Explain, ada, TARGET)  # wrong
    await testing.click(Explain(), ada, Roll())  # wrong
    await testing.pick(Color(), None, TARGET)  # wrong
    await testing.pick(Color(), picked=[5])  # wrong
    await ada.send("Hi")  # wrong
