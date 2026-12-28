"""The bot shares itself, and waits for events with short words."""

from typing import Any

import pytest

import fake_discord
from phobos import bot
from phobos import commands
from phobos import errors
from phobos import events
from phobos import models
from phobos import plugins
from phobos import restful
from phobos import shared
from phobos import testing


class MyBot(bot.Bot):
    """With something of its own."""

    motto = "Be kind"


class MyREST(restful.RESTClient):
    """With something of its own."""


async def test_every_style_can_ask_for_the_bot_and_its_client(room) -> None:
    rest = MyREST("fake-token", url=room.api.url)
    known = room.make_bot().gateway
    app = MyBot("fake-token", gateway_client=known, rest_client=rest)
    got: dict[str, tuple[Any, ...]] = {}

    @app.listen
    async def on_message(
        event: events.MessageCreate,
        this: shared.Shared[bot.Bot],
        mine: shared.Shared[MyBot],
        client: shared.Shared[restful.RESTClient],
        my_client: shared.Shared[MyREST],
    ) -> None:
        got["handler"] = (this, mine, client, my_client)

    plugin = plugins.Plugin("some")

    @plugin.command()
    async def motto(
        context: plugins.Context,
        this: shared.Shared[MyBot],
        client: shared.Shared[restful.RESTClient],
    ) -> None:
        """Say it."""
        got["command"] = (this, client)
        await context.respond(this.motto)

    async def prepare() -> None:
        await app.plugins.load(plugin)

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare):
        await fake_discord.until(room.uploads)
        answer = await room.do(ada.use("motto"))
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: "handler" in got)

    assert answer["message"]["content"] == "Be kind"
    assert got == {
        "handler": (app, app, rest, rest),
        "command": (app, rest),
    }


async def test_a_value_of_your_own_wins() -> None:
    app = bot.Bot("t")
    other_client, other_bot = restful.RESTClient("t"), bot.Bot("t")
    needs = {"client": restful.RESTClient, "this": bot.Bot}

    async with app.commands.shared.open(needs) as before:
        assert before == {"client": app.rest, "this": app}
    app.share(restful.RESTClient, other_client)
    app.share(bot.Bot, other_bot)
    async with app.commands.shared.open(needs) as after:
        assert after == {"client": other_client, "this": other_bot}


@commands.command()
async def greet(
    context: bot.Context, rest: shared.Shared[restful.RESTClient]
) -> None:
    """Say hello in another channel."""
    sent = await rest.send_message(5, "Hello")
    await context.respond(f"Sent {sent.id}" if sent else "Sent")


async def test_a_test_gives_a_command_a_client_that_writes_down() -> None:
    context = testing.FakeContext()
    [answer] = await testing.run(greet, context)

    assert answer.content == "Sent"
    [call] = context.rest.calls
    assert call == testing.Call(name="send", arguments=(5, "Hello"))

    message = models.Message(
        id=models.Snowflake(7),
        channel_id=models.Snowflake(5),
        author=models.User(id=models.Snowflake(1)),
    )
    context.rest.answers["send"] = message
    assert (await testing.run(greet, context))[0].content == "Sent 7"


async def test_a_function_that_you_call_yourself_gets_a_client() -> None:
    @plugins.Plugin("some").listen
    async def welcome(
        event: events.MessageCreate, rest: shared.Shared[restful.RESTClient]
    ) -> None:
        await rest.send_message(5, f"Hello {event.author.username}")

    context = testing.FakeContext()
    event = testing.message("hi", context)
    for kind in (restful.RESTClient, MyREST):
        await welcome(event, context.rest.make_client(kind))

    call = testing.Call(
        name="send", arguments=(5, f"Hello {event.author.username}")
    )
    assert context.rest.calls == [call, call]


@pytest.mark.parametrize("kind", [models.Member, dict, "RESTClient", None])
def test_only_a_client_can_be_made(kind) -> None:
    with pytest.raises(ValueError, match="Write make_client"):
        testing.FakeContext().rest.make_client(kind)


async def test_a_message_that_is_empty_fails_also_here() -> None:
    client = testing.FakeContext().rest.make_client(restful.RESTClient)

    with pytest.raises(errors.InvalidMessageError):
        await client.send_message(5, "")


async def test_a_test_can_share_a_client_of_its_own() -> None:
    class Quiet:
        async def send_message(self, channel_id: int, text: str) -> None:
            return None

    context = testing.FakeContext(shared={restful.RESTClient: Quiet()})
    [answer] = await testing.run(greet, context)

    assert answer.content == "Sent"
    assert context.rest.calls == []


async def test_a_test_knows_every_call_of_the_client() -> None:
    @commands.command()
    async def regions(
        context: bot.Context, rest: shared.Shared[restful.RESTClient]
    ) -> None:
        """No method of a model makes these calls."""
        found = await rest.list_voice_regions()
        bans = [each async for each in rest.guild_bans(2)]
        await context.respond(f"{len(found)} and {len(bans)}")

    context = testing.FakeContext()
    with pytest.raises(ValueError, match="the test gives no answer"):
        await testing.run(regions, context)
    context.rest.answers["list_voice_region"] = []
    with pytest.raises(ValueError, match="mean list_voice_regions"):
        await testing.run(regions, context)
    del context.rest.answers["list_voice_region"]
    context.rest.answers |= {"list_voice_regions": [1, 2], "guild_bans": [3]}

    assert (await testing.run(regions, context))[0].content == "2 and 1"


async def test_a_command_waits_for_the_next_message_of_its_person(
    room,
) -> None:
    app = room.make_bot()

    @app.command()
    async def name(context: bot.Context) -> None:
        """Ask for a name."""
        await context.respond("What is your name?")
        try:
            answer = await app.wait_for(
                events.MessageCreate,
                lambda event: bool(event.content),
                seconds=5,
                author=context.user,
                channel_id=context.channel_id,
            )
        except TimeoutError:
            return
        await app.rest.send_message(5, f"Hello {answer.content}!")

    ada, bob = (fake_discord.FakePerson(room.api) for _ in range(2))
    async with room.running(app):
        await fake_discord.until(room.uploads)
        await room.do(ada.use("name"))
        await fake_discord.until(lambda: len(app.dispatcher.handlers) > 3)
        for person, text in ((bob, "Bob"), (ada, ""), (ada, "Ada")):
            await room.discord.send("MESSAGE_CREATE", person.write(text))
        await fake_discord.until(lambda: "Hello Ada!" in room.said())

    assert "Hello Bob!" not in room.said()


async def test_a_stream_of_the_bot_takes_fields(room) -> None:
    app = room.make_bot()
    ada, bob = (fake_discord.FakePerson(room.api) for _ in range(2))

    async with room.running(app):
        with app.stream(events.MessageCreate, author=bob.id) as messages:
            for person, text in ((ada, "one"), (bob, "two")):
                await room.discord.send("MESSAGE_CREATE", person.write(text))
            assert (await anext(messages)).content == "two"
        with (
            pytest.raises(ValueError, match="no field 'autor'"),
            app.stream(events.MessageCreate, autor=bob.id),
        ):
            pass
