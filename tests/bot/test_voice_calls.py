"""A whole bot in a voice call, from the command to the end."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import time
from typing import Any

import pytest

from bot import bot_room
import fake_discord
from phobos import audio
from phobos import bot
from phobos import errors
from phobos import events
from phobos import intents as intents_lib
from phobos import interactions
from phobos import listeners
from phobos import models
from phobos import plugins
from phobos import voice
from voice import tones
from voice import towns

GUILD, LOUNGE, STUDIO = towns.GUILD, towns.LOUNGE, towns.STUDIO


@pytest.fixture
async def channels(room) -> AsyncGenerator[fake_discord.FakeChannels]:
    """The voice channels of the server in which Ada writes."""
    async with fake_discord.FakeChannels(GUILD, LOUNGE, STUDIO) as channels:
        room.discord.voice = channels
        yield channels


@pytest.fixture
async def ada(room) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(room.api)


def make_channel(**fields: Any) -> models.Channel:
    """Returns a channel as an option or a REST call brings it."""
    raw = {
        "id": str(LOUNGE),
        "type": 2,
        "guild_id": str(GUILD),
        "name": "Lounge",
    }
    return models.decode(models.encode(raw | fields), models.Channel)


def knows_itself(app: bot.Bot) -> bool:
    """Whether Discord has said yet who the bot is."""
    try:
        return bool(app.me)
    except errors.NotConnectedError:
        return False


@contextlib.asynccontextmanager
async def online(room, app: bot.Bot) -> AsyncGenerator[None]:
    """Runs a bot, and waits until it knows its own account."""
    async with room.running(app):
        await fake_discord.until(lambda: knows_itself(app))
        yield


async def test_a_command_plays_a_song(room, channels, ada, tmp_path) -> None:
    path = tones.write_sound(tmp_path / "tone.wav", seconds=0.2)
    app = room.make_bot()

    @app.command(description="Play a song")
    async def play(context: interactions.Context) -> None:
        await context.respond("Here it comes")
        async with (
            app.join_call(GUILD, LOUNGE) as call,
            voice.Player(call) as player,
        ):
            player.add(audio.open_file(path, volume=0.5), title="tone")
            await player.wait()
        await context.respond("That was it")

    async with room.running(app):
        async with (
            towns.visit(channels.rooms[LOUNGE]) as listener,
            towns.listening(listener) as heard,
        ):
            await fake_discord.until(room.uploads)
            await room.do(ada.use("play"))
            await fake_discord.until(lambda: len(heard) == 16)
            await fake_discord.until(lambda: channels.place is None)
            await fake_discord.until(
                lambda: room.answers_to_clicks()[-1:] == ["That was it"]
            )

    assert 4_000 < max(abs(each).max() for each in tones.hear(heard)) < 6_000
    assert channels.wishes == [None, LOUNGE, None]


@pytest.mark.parametrize("kind", [2, 13])
async def test_a_channel_is_enough(room, channels, kind) -> None:
    app = room.make_bot()
    async with online(room, app), towns.visit(channels.rooms[LOUNGE]):
        channel = make_channel(type=kind)
        async with app.join_call(channel, self_deaf=True) as call:
            assert channels.place == LOUNGE
            with pytest.raises(errors.AlreadyUsedError):
                async with app.join_call(GUILD, STUDIO):
                    pytest.fail("One server, one call.")
            await call.play(towns.Sound(1).play())
    assert [state["self_deaf"] for state in channels.states] == [
        False,
        True,
        False,
    ]


async def test_the_time_for_the_first_person_can_be_short(
    room, channels
) -> None:
    app = room.make_bot()
    async with online(room, app):
        with pytest.raises(errors.VoiceClosedError, match=r"0\.1 seconds"):
            async with app.join_call(
                GUILD, LOUNGE, seconds=0.1, self_mute=True
            ):
                pytest.fail("Nobody is there.")
    assert channels.states[1]["self_mute"]


# Mistakes.


@pytest.mark.parametrize(
    ("place", "words"),
    [
        ((1, None), "a int and a NoneType. A VoiceState has no channel_id"),
        ((1,), r"app\.join_call\(guild_id, channel_id\) with two IDs"),
        (("1", "2"), "a str and a str"),
        ((GUILD, make_channel()), "a int and a Channel"),
        ((make_channel(), 2), "a Channel and a int"),
        ((make_channel(type=0),), "Lounge is no voice channel, .* GUILD_TEXT"),
        ((make_channel(type=99),), "Lounge is no voice channel, .*99"),
        ((make_channel(guild_id=None),), r"guild_id, channel\.id"),
    ],
)
async def test_a_wrong_place_is_explained(
    room, channels, place, words
) -> None:
    app = room.make_bot()
    async with online(room, app):
        with pytest.raises(ValueError, match=words):
            async with app.join_call(*place):
                pytest.fail("Where is this?")
    assert not channels.wishes


async def test_a_missing_intent_is_found_before_discord_hears_of_it(
    room, channels
) -> None:
    app = room.make_bot(intents=intents_lib.Intents.GUILDS)
    async with online(room, app):
        with pytest.raises(ValueError, match="intent GUILD_VOICE_STATES"):
            async with app.join_call(GUILD, LOUNGE):
                pytest.fail("Discord could not answer.")
    assert not channels.wishes


async def test_a_call_needs_a_bot_that_is_online(room, channels) -> None:
    app = room.make_bot()
    with pytest.raises(errors.NotConnectedError, match="in a handler or a"):
        async with app.join_call(GUILD, LOUNGE):
            pytest.fail("The bot is offline.")
    assert not channels.wishes


async def test_a_bot_that_was_checked_joins_as_always(room, channels) -> None:
    app = room.make_bot()
    for _ in range(2):
        await app.check()
        # It is not on its way out. It was never online.
        with pytest.raises(errors.NotConnectedError, match="in a handler or"):
            async with app.join_call(GUILD, LOUNGE):
                pytest.fail("The bot is offline.")
    async with online(room, app), towns.visit(channels.rooms[LOUNGE]):
        async with app.join_call(GUILD, LOUNGE) as call:
            await call.play(towns.Sound(1).play())
    assert channels.wishes == [None, LOUNGE, None]


# The end of the bot.


async def hears_more(server: fake_discord.FakeVoice, count: int) -> None:
    """Waits until so many sounds of the bot have arrived."""
    await fake_discord.until(
        lambda: len(server.heard_from(towns.BOT)) >= count
    )


async def end(task: asyncio.Task[None]) -> float:
    """Ends a bot as Ctrl+C would. Returns how long that took."""
    started = time.monotonic()
    task.cancel()
    await asyncio.wait([task], timeout=20)
    assert task.cancelled()
    return time.monotonic() - started


@pytest.mark.parametrize("style", ["command", "listener", "timer", "player"])
async def test_the_end_does_not_wait_for_the_song(
    room, channels, ada, caplog, style
) -> None:
    app = room.make_bot()
    radio = towns.Sound(None)
    closes = []

    async def play() -> None:
        try:
            async with app.join_call(GUILD, LOUNGE) as call:
                if style == "player":
                    async with voice.Player(call) as player:
                        player.add(radio.play())
                        player.add(towns.Sound(None).play())
                        await player.wait()
                await call.play(radio.play())
        finally:
            closes.append(room.discord.connection.close_code)

    @app.command(name="play", description="Play a song")
    async def command(context: interactions.Context) -> None:
        await context.respond("Here it comes")
        await play()

    @app.listen()
    async def hear(event: events.MessageCreate) -> None:
        await play()

    if style == "timer":

        @app.every(bot_room.SOON)
        async def tick() -> None:
            if knows_itself(app):
                await play()

    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        if style == "listener":
            await room.discord.send("MESSAGE_CREATE", ada.write("play"))
        elif style != "timer":
            await fake_discord.until(room.uploads)
            await room.do(ada.use("play"))
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        assert await end(task) < 1.5

    # It left while the gateway was still there to hear it.
    assert channels.wishes == [None, LOUNGE, None]
    assert closes == [None]
    assert radio.notes == ["starts", "closed"]
    assert not [each for each in caplog.records if each.levelname != "INFO"]


async def test_a_plugin_can_hold_a_call_open(room, channels, caplog) -> None:
    notes: list[str] = []

    class Radio(plugins.Plugin):
        """It plays without a task of its own that waits."""

        name = "radio"

        async def on_load(self, scope: plugins.Scope) -> None:
            self.scope = scope

        @listeners.listen()
        async def play(self, event: events.MessageCreate) -> None:
            call = await self.scope.enter(app.join_call(GUILD, LOUNGE))
            player = await self.scope.enter(voice.Player(call))
            player.add(towns.Sound(None).play())
            notes.append("plays")

    app = room.make_bot()
    await app.plugins.load(Radio())
    ada = fake_discord.FakePerson(room.api)
    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        await room.discord.send("MESSAGE_CREATE", ada.write("play"))
        await fake_discord.until(lambda: notes)
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        assert await end(task) < 1.5
    assert channels.wishes == [None, LOUNGE, None]
    assert not [each for each in caplog.records if each.levelname != "INFO"]


def make_radio(style: str, load: plugins.LoadFunction) -> plugins.Plugin:
    """Returns a plugin that opens everything while it loads."""
    if style == "decorator":
        radio = plugins.Plugin("radio")
        radio.when_loaded(load)
        return radio

    class Radio(plugins.Plugin):
        name = "radio"

        async def on_load(self, scope: plugins.Scope) -> None:
            await load(scope)

    return Radio()


@pytest.mark.parametrize("style", ["class", "decorator"])
async def test_a_plugin_that_holds_a_call_ends_in_its_turn(
    room, channels, caplog, style
) -> None:
    app = room.make_bot()
    notes: list[str] = []

    @contextlib.asynccontextmanager
    async def transaction(name: str) -> AsyncGenerator[None]:
        try:
            yield
        except BaseException as error:
            notes.append(f"{name} rolls back: {type(error).__name__}")
            raise
        notes.append(f"{name} saves")

    async def load(scope: plugins.Scope) -> None:
        await scope.enter(transaction("radio"))
        call = await scope.enter(app.join_call(GUILD, LOUNGE))
        player = await scope.enter(voice.Player(call))
        player.add(towns.Sound(None).play())

    class Statistics(plugins.Plugin):
        """It uses the radio, so it has to end first."""

        name = "statistics"
        needs = ("radio",)

        async def on_load(self, scope: plugins.Scope) -> None:
            await scope.enter(transaction("statistics"))

    async with (
        online(room, app),
        towns.visit(channels.rooms[LOUNGE]),
    ):
        await app.plugins.load(make_radio(style, load))
        await app.plugins.load(Statistics())
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        started = time.monotonic()
        app.stop()
        await fake_discord.until(lambda: len(notes) == 2)
        assert time.monotonic() - started < 1.5

    assert notes == ["statistics saves", "radio saves"]
    assert channels.wishes == [None, LOUNGE, None]
    assert not [each for each in caplog.records if each.levelname == "ERROR"]


async def test_the_end_does_not_wait_for_a_plugin_that_still_joins(
    room, channels
) -> None:
    app = room.make_bot()

    async def load(scope: plugins.Scope) -> None:
        # Nobody is there, so this waits for the first person.
        await scope.enter(app.join_call(GUILD, LOUNGE))

    async with room.running(app) as task:
        await fake_discord.until(lambda: knows_itself(app))
        loading = asyncio.create_task(
            app.plugins.load(make_radio("class", load))
        )
        await fake_discord.until(lambda: channels.rooms[LOUNGE].callers)
        assert await end(task) < 1.5
        await asyncio.wait([loading], timeout=5)
        assert loading.done()
        assert loading.cancelled() or loading.exception()
    assert channels.wishes == [None, LOUNGE, None]


async def test_a_plugin_joins_again_after_somebody_threw_the_bot_out(
    room, channels
) -> None:
    players: list[voice.Player] = []
    app = room.make_bot()
    radio = plugins.Plugin("radio")

    @radio.when_loaded
    async def start(scope: plugins.Scope) -> None:
        @scope.listen()
        async def play(event: events.MessageCreate) -> None:
            call = await scope.enter(app.join_call(GUILD, LOUNGE))
            player = await scope.enter(voice.Player(call))
            player.add(towns.Sound(None).play())
            players.append(player)

    await app.plugins.load(radio)
    ada = fake_discord.FakePerson(room.api)
    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        for _ in range(3):
            await room.discord.send("MESSAGE_CREATE", ada.write("play"))
            await fake_discord.until(lambda: players)
            before = channels.rooms[LOUNGE].heard_from(towns.BOT)
            await hears_more(channels.rooms[LOUNGE], len(before) + 3)
            await channels.move(None)
            with pytest.raises(errors.VoiceClosedError):
                await asyncio.wait_for(players.pop().wait(), 5)
        assert await end(task) < 1.5
    # The calls that were over early did not say goodbye once more.
    assert channels.wishes == [None, LOUNGE] * 3 + [None]


@pytest.mark.parametrize("follow", [False, True])
async def test_a_bot_follows_a_move_only_if_it_wants_to(
    room, channels, ada, follow
) -> None:
    app = room.make_bot()
    ends: list[errors.VoiceClosedError] = []

    @app.command(description="Play a song")
    async def play(context: interactions.Context) -> None:
        await context.respond("Here it comes")
        try:
            async with app.join_call(GUILD, LOUNGE, follow=follow) as call:
                await call.play(towns.Sound(None).play())
        except errors.VoiceClosedError as error:
            ends.append(error)

    studio = channels.rooms[STUDIO]
    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
        towns.visit(studio),
    ):
        await fake_discord.until(room.uploads)
        await room.do(ada.use("play"))
        await hears_more(channels.rooms[LOUNGE], 3)
        await channels.move(STUDIO)
        if follow:
            await hears_more(studio, 3)
        else:
            await fake_discord.until(lambda: ends)
            assert not studio.heard_from(towns.BOT)
        assert await end(task) < 1.5
    assert channels.place is None
    assert len(ends) == (not follow)


async def test_a_call_ends_before_the_plugin_that_it_may_need(
    room, channels, ada
) -> None:
    app = room.make_bot()
    notes: list[str] = []

    @app.listen()
    async def play(event: events.MessageCreate) -> None:
        async with app.join_call(GUILD, LOUNGE) as call:
            try:
                await call.play(towns.Sound(None).play())
            finally:
                await asyncio.sleep(0.05)  # Slower than unloading.
                notes.append("the call ends")

    await app.plugins.load(bot_room.Noted("database", notes))
    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        await room.discord.send("MESSAGE_CREATE", ada.write("play"))
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        await end(task)
    assert notes == ["database loads", "the call ends", "database unloads"]


async def test_nobody_joins_while_the_bot_ends(room, channels, ada) -> None:
    app = room.make_bot()
    problems: list[errors.PhobosError] = []

    @app.listen()
    async def play(event: events.MessageCreate) -> None:
        try:
            async with app.join_call(GUILD, LOUNGE) as call:
                await call.play(towns.Sound(None).play())
        finally:
            try:
                async with app.join_call(GUILD, STUDIO):
                    pytest.fail("It is too late.")
            except errors.NotConnectedError as error:
                problems.append(error)

    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        await room.discord.send("MESSAGE_CREATE", ada.write("play"))
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        assert await end(task) < 1.5
    assert "on its way out" in str(problems[0])
    assert STUDIO not in channels.wishes


async def test_code_that_does_not_let_go_ends_after_a_time(
    room, channels, ada, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.bot.calls._PATIENCE", 0.05)
    app = room.make_bot()
    can_end = asyncio.Event()

    @app.listen()
    async def play(event: events.MessageCreate) -> None:
        async with app.join_call(GUILD, LOUNGE) as call:
            try:
                await call.play(towns.Sound(None).play())
            finally:
                await can_end.wait()

    class Last(plugins.Plugin):
        """It unloads after the calls got their time."""

        name = "last"

        async def on_load(self, scope: plugins.Scope) -> None:
            await scope.enter(self.let_go())

        @contextlib.asynccontextmanager
        async def let_go(self) -> AsyncGenerator[None]:
            yield
            can_end.set()

    await app.plugins.load(Last())
    async with (
        room.running(app) as task,
        towns.visit(channels.rooms[LOUNGE]),
    ):
        await room.discord.send("MESSAGE_CREATE", ada.write("play"))
        await fake_discord.until(
            lambda: len(channels.rooms[LOUNGE].heard_from(towns.BOT)) > 3
        )
        assert await end(task) < 1.5
    assert channels.place is None
