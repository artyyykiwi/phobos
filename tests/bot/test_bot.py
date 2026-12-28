"""A whole bot does its work."""

import asyncio
import logging
from typing import Annotated, override

import pytest

from bot import bot_room
import fake_discord
from phobos import bot
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import hooks
from phobos import intents
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import restful
from phobos import sharding
from phobos import shared


def row_of(button: components.FunctionButton[components.Empty]) -> list:
    """Returns what shows one button under a message."""
    return [layouts.row(button.build(components.Empty()))]


async def test_a_bot_answers_a_mention_and_a_command(room) -> None:
    app = room.make_bot()

    @app.listen()
    async def greet(event: events.MessageCreate) -> None:
        if not event.author.bot and app.me in event.mentions:
            await app.rest.send_message(event.channel_id, "Pong!")

    @app.command()
    async def ping(context: interactions.Context) -> None:
        """Check that the bot is awake."""
        await context.respond("Pong!")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await room.discord.send(
            "MESSAGE_CREATE",
            ada.write("<@1> hello")
            | {"mentions": [{"id": "1", "username": "bot", "member": {}}]},
        )
        answer = await room.do(ada.use("ping"))
        await fake_discord.until(lambda: "Pong!" in room.said())

    assert answer["message"]["content"] == "Pong!"
    assert room.said() == ["hello", "<@1> hello", "Pong!"]
    assert room.discord.connection.close_code == 1000


async def test_a_command_can_be_a_class(room) -> None:
    class Ping(commands.Command):
        name = "ping"
        description = "Check that the bot is awake"

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond("Pong!")

    app = room.make_bot()
    app.add(Ping())

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        answer = await room.do(ada.use("ping"))

    assert answer["message"]["content"] == "Pong!"


async def test_a_bot_has_every_decorator_of_a_plugin(room) -> None:
    app = room.make_bot()
    ticks = []

    @app.button("again", "Again", components.Empty)
    async def again(
        context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond("clicked")

    @app.form(
        "note",
        "Note",
        components.Empty,
        fields={"text": components.TextField("?")},
    )
    async def note(
        context: interactions.Context, state: components.Empty, text: str
    ) -> None:
        await context.respond(text)

    @app.command()
    async def survey(context: interactions.Context) -> None:
        """Show a button."""
        await context.respond("A button", components=row_of(again))

    @app.command()
    async def write(context: interactions.Context) -> None:
        """Open a form."""
        await context.open_form(note.build(components.Empty()))

    @app.user_command("Greet")
    async def greet(context: interactions.Context, who: models.User) -> None:
        await context.respond(f"hi {who.username}")

    @app.message_command("Quote")
    async def quote(
        context: interactions.Context, message: models.Message
    ) -> None:
        await context.respond(f"> {message.content}")

    @app.every(bot_room.SOON)
    async def tick() -> None:
        ticks.append(app.me.id)

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        shown = (await room.do(ada.use("survey")))["message"]
        await room.do(ada.press("Again", shown))
        texts = [
            (await room.do(raw))["message"]["content"]
            for raw in (
                ada.right_click("Greet", 2, {"id": "8", "username": "eve"}),
                ada.right_click("Quote", 3, ada.write("so true")),
            )
        ]
        await room.do(ada.use("write"))
        texts.append(
            (await room.do(ada.fill(text="a note")))["message"]["content"]
        )
        await fake_discord.until(lambda: len(ticks) > 1)
        await fake_discord.until(room.answers_to_clicks)

    assert texts == ["hi eve", "> so true", "a note"]
    assert room.answers_to_clicks() == ["clicked"]
    assert set(ticks) == {1}


def test_me_before_the_bot_is_connected_is_a_loud_mistake() -> None:
    app = bot.Bot("fake-token")

    with pytest.raises(errors.NotConnectedError, match="after connecting"):
        _ = app.me


async def test_me_follows_a_new_name(room) -> None:
    app = room.make_bot()
    heard = asyncio.Queue()

    @app.listen()
    async def on_change(event: events.UserUpdate) -> None:
        heard.put_nowait((app.me, models.MentionedUser(id=event.id)))

    async with room.running(app):
        await room.discord.send("USER_UPDATE", {"id": "1", "username": "new"})
        async with asyncio.timeout(5):
            me, mentioned = await heard.get()
        room.api.reply_next({"id": "1", "username": "newer"})
        assert (await me.fetch()).username == "newer"

    assert me.username == "new"
    assert type(me) is models.User
    assert me in (mentioned,)  # Its class is another one.


async def test_a_slow_handler_does_not_delay_the_next_event(room) -> None:
    app = room.make_bot()
    heard = []
    can_go_on = asyncio.Event()

    @app.listen()
    async def slow(event: events.MessageCreate) -> None:
        heard.append(event.content)
        await can_go_on.wait()
        heard.append(f"{event.content} is done")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await room.discord.send("MESSAGE_CREATE", ada.write("one"))
        await room.discord.send("MESSAGE_CREATE", ada.write("two"))
        await fake_discord.until(lambda: len(heard) == 2)
        before = [*heard]
        can_go_on.set()
        await fake_discord.until(lambda: len(heard) == 4)

    assert before == ["one", "two"]


class Database:
    """A shared value."""

    name = "bot.db"


async def test_everything_can_ask_for_a_shared_value(room) -> None:
    app = room.make_bot()
    app.share(Database, Database())
    heard = []

    @app.listen()
    async def on_message(
        event: events.MessageCreate, db: shared.Shared[Database]
    ) -> None:
        heard.append(db.name)

    @app.button("name", "Name", components.Empty)
    async def name(
        context: interactions.Context,
        state: components.Empty,
        db: shared.Shared[Database],
    ) -> None:
        await context.respond(f"button {db.name}")

    @app.command()
    async def show(
        context: interactions.Context, db: shared.Shared[Database]
    ) -> None:
        """Show the name."""
        await context.respond(db.name, components=row_of(name))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        shown = (await room.do(ada.use("show")))["message"]
        await room.do(ada.press("Name", shown))
        await fake_discord.until(lambda: heard and room.answers_to_clicks())

    assert [*heard, shown["content"]] == ["bot.db", "bot.db"]
    assert room.answers_to_clicks() == ["button bot.db"]


async def test_checks_and_hooks_of_the_bot_go_around_all_it_does(
    room,
) -> None:
    order = []

    @hooks.hook
    async def noted(context):
        order.append("before")
        yield
        order.append("after")

    async def anybody(context) -> None:
        order.append("check")

    app = room.make_bot(checks=[anybody], hooks=[noted])

    @app.button("ok", "Okay", components.Empty)
    async def okay(
        context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond("button")

    @app.command()
    async def show(context: interactions.Context) -> None:
        """Show a button."""
        await context.respond("A button", components=row_of(okay))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        shown = (await room.do(ada.use("show")))["message"]
        await fake_discord.until(lambda: "after" in order)
        for_command = [*order]
        order.clear()
        await room.do(ada.press("Okay", shown))
        await fake_discord.until(lambda: "after" in order)

    assert sorted(for_command) == ["after", "before", "check"]
    assert order == for_command


@pytest.mark.parametrize(
    "setting", ["checks", "hooks", "ephemeral", "needs", "guild_only", "nsfw"]
)
def test_a_setting_in_the_class_of_a_bot_is_refused(setting) -> None:
    """Without this, a bot that is only for its owner is for everybody."""
    mine = type("MyBot", (bot.Bot,), {setting: (hooks.guild_only,)})

    with pytest.raises(errors.CommandError, match=f"^MyBot: .*{setting}"):
        mine("a-token")


async def test_with_a_prefix_commands_also_work_in_chat(room, caplog) -> None:
    app = room.make_bot(prefix="!")

    @app.command()
    async def roll(
        context: interactions.Context,
        sides: Annotated[int, commands.integer("How many")] = 6,
    ) -> None:
        """Roll a die."""
        await context.respond(f"1 of {sides}")

    ada = fake_discord.FakePerson(room.api)
    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            for text in ("!roll 20", "<@1> roll"):
                await room.discord.send("MESSAGE_CREATE", ada.write(text))
            await fake_discord.until(lambda: len(room.said()) == 4)

    assert sorted(room.said()[2:]) == ["1 of 20", "1 of 6"]
    assert "Without the intent MESSAGE_CONTENT" in caplog.text
    assert "| intents.Intents.MESSAGE_CONTENT, and turn it on" in caplog.text


async def test_without_any_prefix_a_mention_is_enough(room) -> None:
    app = room.make_bot(prefix=())

    @app.command()
    async def roll(context: interactions.Context) -> None:
        """Roll a die."""
        await context.respond("You rolled 6")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await room.discord.send("MESSAGE_CREATE", ada.write("<@1> roll"))
        await fake_discord.until(lambda: len(room.said()) == 2)

    assert room.said() == ["<@1> roll", "You rolled 6"]


@pytest.mark.parametrize(
    ("settings", "is_warned"),
    [
        ({"prefix": "!"}, True),
        ({"prefix": "!", "intents": [*intents.Intents]}, False),
        ({"prefix": ()}, False),  # Only by mention, as people wanted.
        ({}, False),
    ],
)
async def test_the_warning_about_the_prefix_comes_only_if_it_is_true(
    room, caplog, settings, is_warned
) -> None:
    wanted = settings.pop("intents", intents.UNPRIVILEGED)
    app = room.make_bot(intents=intents.Intents(sum(wanted)), **settings)

    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            pass

    assert ("MESSAGE_CONTENT" in caplog.text) == is_warned


async def test_errors_of_commands_and_buttons_reach_the_error_handler(
    room,
) -> None:
    app = room.make_bot()
    caught = []

    @app.handles_errors
    async def report(context: interactions.Context, error: Exception) -> None:
        caught.append(str(error))
        await context.respond("Sorry")

    @app.button("break", "Break", components.Empty)
    async def broken(
        context: interactions.Context, state: components.Empty
    ) -> None:
        raise RuntimeError("the button broke")

    @app.command()
    async def fail(context: interactions.Context, how: str) -> None:
        """Fail, or show a button."""
        if how == "at once":
            raise RuntimeError("the command broke")
        await context.respond("A button", components=row_of(broken))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        first = await room.do(ada.use("fail", how="at once"))
        shown = (await room.do(ada.use("fail", how="later")))["message"]
        await room.do(ada.press("Break", shown))
        await fake_discord.until(room.answers_to_clicks)

    assert caught == ["the command broke", "the button broke"]
    assert first["message"]["content"] == "Sorry"
    assert room.answers_to_clicks() == ["Sorry"]


async def test_every_other_error_goes_to_the_log_and_nobody_sees_the_token(
    room, caplog
) -> None:
    app = room.make_bot()

    @app.listen()
    async def on_message(event: events.MessageCreate) -> None:
        raise RuntimeError("the handler broke")

    @app.every(bot_room.SOON)
    async def tick() -> None:
        raise RuntimeError("the timer broke")

    @app.command()
    async def fail(context: interactions.Context) -> None:
        """Fail."""
        raise RuntimeError("the command broke")

    ada = fake_discord.FakePerson(room.api)
    with caplog.at_level(logging.DEBUG):
        async with room.running(app):
            await fake_discord.until(room.uploads)
            await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
            answer = await room.do(ada.use("fail"))
            for what in ("handler", "timer", "command"):
                await fake_discord.until(
                    lambda what=what: f"the {what} broke" in caplog.text
                )

    assert "broke" not in answer["message"]["content"]
    assert "fake-token" not in caplog.text


def test_a_token_is_hidden_at_once() -> None:
    for token in ("very-secret", models.Secret("very-secret")):
        app = bot.Bot(token)

        assert "very-secret" not in str(vars(app))
        assert "very-secret" not in repr(app)
        assert "very-secret" not in str(vars(app.rest))
        assert "very-secret" not in str(vars(app.gateway))


@pytest.mark.parametrize("token", ["", "  ", None])
def test_a_missing_token_says_what_to_check(token) -> None:
    with pytest.raises(ValueError, match="Check DISCORD_TOKEN"):
        bot.Bot(token)


async def test_a_sharded_gateway_works_in_the_place_of_the_client(
    room,
) -> None:
    many = sharding.ShardedGateway(
        "fake-token",
        intents=intents.Intents.GUILDS,
        count=2,
        max_concurrency=2,
        url=room.discord.url,
    )
    app = bot.Bot(
        "fake-token",
        gateway_client=many,
        rest_client=restful.RESTClient("fake-token", url=room.api.url),
    )
    heard = []

    @app.command()
    async def ping(context: interactions.Context) -> None:
        """Answer."""

    @app.listen()
    async def on_guild(event: events.GuildCreate) -> None:
        heard.append(event.id)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        for number in (0, 1):
            await room.discord.find_session(number).send(
                "GUILD_CREATE", {"id": str(number << 22)}
            )
        await fake_discord.until(lambda: len(heard) == 2)
        await fake_discord.until(room.uploads)

    assert [each.close_code for each in room.discord.connections] == [
        1000,
        1000,
    ]
    assert len(room.uploads()) == 1  # Each shard sends Ready.


def test_the_bot_takes_the_intents_of_its_gateway() -> None:
    wanted = intents.Intents.GUILDS
    client = gateway.GatewayClient("fake-token", intents=wanted)

    assert bot.Bot("t").gateway.intents == intents.UNPRIVILEGED
    assert bot.Bot("t", intents=wanted).gateway.intents == wanted
    app = bot.Bot("t", intents=wanted, gateway_client=client)
    assert app.gateway is client
    with pytest.raises(ValueError, match="different intents"):
        bot.Bot("t", intents=intents.UNPRIVILEGED, gateway_client=client)


async def test_two_bots_run_in_one_program(room) -> None:
    heard = []
    apps = [room.make_bot(), room.make_bot()]
    for number, app in enumerate(apps):

        @app.listen()
        async def on_message(event: events.MessageCreate, *, n=number) -> None:
            heard.append(n)

    ada = fake_discord.FakePerson(room.api)
    async with room.running(apps[0]), room.running(apps[1]):
        first, second = room.discord.sessions
        await second.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: heard)
        await first.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: len(heard) == 2)

    assert heard == [1, 0]


async def test_wait_for_and_stream_work_beside_the_handlers(room) -> None:
    app = room.make_bot()

    class Named(listeners.NamedListener):
        async def on_message_create(self, event) -> None:
            await app.dispatcher.wait_for(events.MessageDelete, seconds=5)
            await app.rest.send_message(event.channel_id, "gone")

    app.add_listener(Named())
    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        with app.dispatcher.stream(events.MessageCreate) as messages:
            await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
            async with asyncio.timeout(5):
                event = await anext(messages)
        await room.discord.send("MESSAGE_DELETE", {"id": "1", "channel_id": 5})
        await fake_discord.until(lambda: "gone" in room.said())

    assert event.content == "hello"
