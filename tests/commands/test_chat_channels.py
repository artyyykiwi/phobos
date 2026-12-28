"""In chat, people can name only the channels that they see."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
import json
from typing import override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import options
from phobos import permissions
from phobos import plugins
from phobos import restful
from phobos import testing
from phobos.restful import transport

P = permissions.Permissions
SERVER, HERE = 20, 5
PRIVATE_THREAD = 12
REFUSAL = (
    "`where` must be a channel of this server that you can see. "
    "Usage: `!post <where> <text>`"
)


class Room:
    """A server with a bot, and Eve who writes `!post <where> <text>`."""

    def __init__(
        self, discord: fake_discord.FakeREST, rest: restful.RESTClient
    ) -> None:
        self.discord = discord
        self.eve = fake_discord.FakePerson(discord, name="eve")
        self.log: list[str] = []
        self.registry = commands.CommandRegistry(rest)
        self.reader = chat.ChatReader(self.registry, rest, prefix="!")

        async def look(context: interactions.Context) -> None:
            self.log.append("check")

        @hooks.hook
        async def note(context: interactions.Context) -> AsyncGenerator[None]:
            self.log.append("hook")
            yield

        @self.registry.command(checks=[look], hooks=[note])
        async def post(
            context: interactions.Context, where: commands.ChannelId, text: str
        ) -> None:
            """Write into a channel."""
            self.log.append(f"{where}: {text}")

    def open(
        self,
        channel_id: int,
        allowed: P | None = P.VIEW_CHANNEL,
        *,
        guild_id: int | None = SERVER,
        kind: int = 0,
    ) -> None:
        """Makes a channel, and says what Eve may do there."""
        self.discord.add_channel(channel_id, guild_id=guild_id, kind=kind)
        if allowed is not None:
            self.discord.permissions[channel_id, self.eve.id] = int(allowed)

    async def say(
        self, text: str, person: fake_discord.FakePerson | None = None
    ) -> list[str]:
        """Writes a message, and returns what the bot answers."""
        raw = (person or self.eve).write(text)
        channel = self.discord.channels[int(raw["channel_id"])]
        size = len(channel)
        event = events.decode("MESSAGE_CREATE", json.dumps(raw).encode())
        await self.reader.handle(event)
        return [message["content"] for message in channel[size:]]

    def questions(self) -> list[str]:
        """Returns what the bot has asked Discord about."""
        calls = self.discord.calls
        return [call.path for call in calls if call.method == "GET"]


@pytest.fixture
async def room() -> AsyncIterator[Room]:
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        yield Room(discord, rest)


@pytest.mark.parametrize("written", ["{}", "<#{}>"])
async def test_only_channels_that_the_person_sees_reach_the_command(
    room, written
) -> None:
    room.open(6)
    room.open(7, P.ADMINISTRATOR)
    # Eve is the boss of another server where the bot is too.
    room.open(90, P.ADMINISTRATOR, guild_id=21)
    room.open(91, P.SEND_MESSAGES | P.MANAGE_MESSAGES)  # Hidden from her.
    room.open(92, None)  # Discord does not know her there.
    room.open(93, guild_id=None)  # Direct messages of somebody.

    for number in (90, 91, 92, 93, 94):  # The last one does not exist.
        assert await room.say(f"!post {written.format(number)} hi") == [
            REFUSAL
        ]
    # Neither the command nor its hook has noticed. The check says who
    # may read how to use it.
    assert room.log == ["check"] * 5
    room.log.clear()

    for number in (6, 7):
        assert await room.say(f"!post {written.format(number)} hi") == []
    assert room.log == [
        *("hook", "check", "6: hi"),
        *("hook", "check", "7: hi"),
    ]


async def test_a_channel_that_the_bot_may_not_see_is_no_other_answer(
    room,
) -> None:
    room.open(6)

    room.discord.refuse_next(403, 50001, "Missing Access")
    first = await room.say("!post 6 hi")
    room.discord.accidents.append(fake_rest.Accident())
    room.discord.refuse_next(403, 50001, "Missing Access")
    second = await room.say("!post 6 hi")

    assert first == second == [REFUSAL]
    assert room.log == ["check"] * 2


async def test_a_private_thread_is_only_for_people_who_surely_see_it(
    room,
) -> None:
    # Discord says what Eve may do in the channel around the thread.
    # That does not say whether somebody has invited her.
    room.open(6, P.VIEW_CHANNEL, kind=PRIVATE_THREAD)
    room.open(7, P.VIEW_CHANNEL | P.MANAGE_THREADS, kind=PRIVATE_THREAD)
    room.open(8, P.VIEW_CHANNEL, kind=11)  # A thread for everybody.
    inside = fake_discord.FakePerson(room.discord, channel_id=6)

    assert await room.say("!post 6 hi") == [REFUSAL]
    assert await room.say("!post 7 hi") == []
    assert await room.say("!post 8 hi") == []
    assert await room.say("!post 6 I am in it", inside) == []

    assert [line for line in room.log if ":" in line] == [
        "7: hi",
        "8: hi",
        "6: I am in it",
    ]


async def test_in_a_direct_message_there_are_no_channels(room) -> None:
    room.open(6)
    direct = fake_discord.FakePerson(
        room.discord, guild_id=None, channel_id=30
    )

    assert await room.say("!post 6 hi", direct) == [REFUSAL]
    assert await room.say("!post 30 hi", direct) == [REFUSAL]

    assert room.log == ["check"] * 2
    assert room.questions() == []


async def test_only_a_channel_from_somewhere_else_costs_a_question(
    room,
) -> None:
    @room.registry.command()
    async def show(
        context: interactions.Context,
        what: commands.RoleId,
        where: commands.ChannelId | None = None,
    ) -> None:
        """Show something."""
        await context.respond(f"{what} {where}")

    assert await room.say("!show 3") == ["3 None"]
    # She writes there, so she sees it.
    assert await room.say(f"!show 3 <#{HERE}>") == [f"3 {HERE}"]
    assert room.questions() == []

    room.open(6)
    assert await room.say("!show 3 6") == ["3 6"]
    assert room.questions() == [
        "/channels/6",
        f"/channels/6/permissions/member/{room.eve.id}",
    ]


@pytest.mark.parametrize("good", [0, 1])
@pytest.mark.parametrize("status", [400, 502])
async def test_without_an_answer_of_discord_the_command_does_not_run(
    room, caplog, monkeypatch, good, status
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    room.open(6)
    room.discord.accidents.extend([fake_rest.Accident()] * good)
    for _ in range(1 if status == 400 else 2):
        room.discord.fail_next(status)

    assert await room.say("!post 6 my secret") == ["Something went wrong."]

    assert room.log == []
    (failure,) = [one for one in caplog.records if one.levelname == "ERROR"]
    assert failure.getMessage() == "!post failed"
    assert failure.exc_info is not None
    assert f"{status}" in str(failure.exc_info[1])
    assert "my secret" not in caplog.text


async def test_a_cancelled_task_in_a_call_is_no_silent_end(
    room, caplog, monkeypatch
) -> None:
    async def get_channel(rest: restful.RESTClient, channel_id: int) -> None:
        connecting = asyncio.create_task(asyncio.sleep(60))
        connecting.cancel()
        await connecting

    monkeypatch.setattr(restful.RESTClient, "get_channel", get_channel)

    assert await room.say("!post 6 hi") == ["Something went wrong."]

    assert room.log == []
    assert "!post failed" in caplog.text


async def test_a_plugin_that_goes_while_discord_answers_does_not_run(
    room, monkeypatch
) -> None:
    @commands.command()
    async def peek(
        context: interactions.Context, where: commands.ChannelId
    ) -> None:
        """Look into a channel."""
        room.log.append("peek")

    class Reports(plugins.Plugin):
        name = "reports"

        def provide_commands(self) -> list[commands.AnyCommand]:
            return [peek]

    asked, may_answer = asyncio.Event(), asyncio.Event()
    get_channel = restful.RESTClient.get_channel

    async def wait(
        rest: restful.RESTClient, channel_id: int
    ) -> models.Channel:
        asked.set()
        await may_answer.wait()
        return await get_channel(rest, channel_id)

    monkeypatch.setattr(restful.RESTClient, "get_channel", wait)
    room.open(6)
    manager = plugins.PluginManager(commands=room.registry)
    await manager.load(Reports())

    async with asyncio.timeout(5):
        saying = asyncio.create_task(room.say("!peek 6"))
        await asked.wait()
        await manager.unload("reports")
        may_answer.set()
        answers = await saying

    assert answers == ["This was just turned off. Please try again."]
    assert room.log == []


async def test_a_private_command_refuses_in_private_too(room) -> None:
    @room.registry.command(ephemeral=True)
    async def peek(
        context: interactions.Context, where: commands.ChannelId
    ) -> None:
        """Look into a channel."""

    assert await room.say("!peek 90") == []

    (direct,) = room.discord.channels[room.discord.direct[room.eve.id]]
    assert direct["content"] == REFUSAL.replace("post", "peek").replace(
        " <text>", ""
    )


async def test_what_is_off_in_this_server_says_only_that(room) -> None:
    async def peek(
        context: interactions.Context, where: commands.ChannelId
    ) -> None:
        """Look into a channel."""

    room.registry.add(
        commands.command()(peek), is_enabled=lambda guild: guild != SERVER
    )

    assert await room.say("!peek 90") == ["This is turned off in this server."]


class PersonOption(options.Option[int | None], frozen=True, kw_only=True):
    """An option of somebody else that makes `None` of a word."""

    kind = models.OptionType.STRING
    wanted = "a number or nobody"

    @override
    def from_json(self, value: object) -> int | None:
        return self.from_text(str(value))

    @override
    def from_text(self, text: str) -> int | None:
        return None if text == "nobody" else int(text)


class Assign(commands.Command):
    name = "assign"
    description = "Give this to somebody"
    who = PersonOption()
    where = commands.channel(default=None)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.who} {self.where}")


async def test_an_option_may_give_none(room) -> None:
    room.registry.add(Assign())
    room.open(91, P.SEND_MESSAGES)  # Hidden from her.

    assert await room.say("!assign 7") == ["7 None"]
    assert await room.say("!assign nobody") == ["None None"]
    assert await testing.say("!assign nobody", Assign()) == ["None None"]
    # Nothing at all is still no channel.
    (refused,) = await room.say("!assign nobody 91")
    assert refused.startswith("`where` must be a channel of this server")
