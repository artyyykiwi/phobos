"""`bot.Started` comes once, when the bot knows its servers."""

import asyncio
import logging
from typing import override

import pytest

import fake_discord
from phobos import bot
from phobos import cache
from phobos import errors
from phobos import events
from phobos import intents
from phobos import listeners
from phobos import plugins
from phobos import sharding
from phobos.bot import starting


def announce(*numbers: int) -> dict[str, object]:
    """Returns the fields of READY that name some servers."""
    return {
        "guilds": [
            {"id": str(number), "unavailable": True} for number in numbers
        ]
    }


def note(app: bot.Bot) -> list[bot.Started]:
    """Lets a bot write down each `Started`."""
    heard: list[bot.Started] = []

    @app.listen
    async def on_start(event: bot.Started) -> None:
        heard.append(event)

    return heard


async def come(room, *numbers: int, **more: object) -> None:
    for number in numbers:
        await room.discord.send(
            "GUILD_CREATE", {"id": str(number), "name": "Hall"} | more
        )


async def settle(room, app: bot.Bot) -> None:
    """Waits until the bot has heard all that Discord has sent."""
    waiting = asyncio.create_task(app.wait_for(events.TypingStart, seconds=5))
    await asyncio.sleep(0)
    await room.discord.send(
        "TYPING_START", {"user_id": "1", "channel_id": "5", "timestamp": 1}
    )
    await waiting


async def test_it_comes_once_when_all_servers_are_there(room) -> None:
    room.discord.ready = announce(1, 2)
    app = room.make_bot()
    heard = note(app)

    async with room.running(app):
        await come(room, 1)
        await settle(room, app)
        assert heard == []
        await come(room, 2)
        await fake_discord.until(lambda: heard)
        assert app.me.username == "bot"

        # Neither a new server nor a new session brings it again.
        await come(room, 3)
        await room.discord.connection.close(4009)
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        await come(room, 1, 2)
        await settle(room, app)

    assert heard == [bot.Started(guild_ids=(1, 2))]


async def test_a_bot_without_servers_starts_at_once(room) -> None:
    app = room.make_bot()
    heard = note(app)

    async with room.running(app):
        await fake_discord.until(lambda: heard)

    assert heard == [bot.Started()]


async def test_without_the_intent_nobody_waits_for_servers(room) -> None:
    room.discord.ready = announce(1, 2)
    app = room.make_bot(intents=intents.Intents.GUILD_MESSAGES)
    heard = note(app)

    async with room.running(app):
        await fake_discord.until(lambda: heard)

    assert heard == [bot.Started()]


async def test_a_server_in_an_outage_does_not_hold_it_up(room) -> None:
    room.discord.ready = announce(1, 2, 3)
    app = room.make_bot()
    heard = note(app)

    async with room.running(app):
        await room.discord.send(
            "GUILD_DELETE", {"id": "1", "unavailable": True}
        )
        await come(room, 2, unavailable=True)
        await come(room, 3)
        await fake_discord.until(lambda: heard)

    assert heard == [bot.Started(guild_ids=(3,))]


async def test_a_server_that_is_gone_again_does_not_count(room) -> None:
    room.discord.ready = announce(1, 2)
    app = room.make_bot()
    heard = note(app)

    async with room.running(app):
        await come(room, 1)
        await room.discord.send("GUILD_DELETE", {"id": "1"})
        await come(room, 2)
        await fake_discord.until(lambda: heard)

    assert heard == [bot.Started(guild_ids=(2,))]


async def test_a_server_that_never_comes_does_not_hold_it_up(
    room, monkeypatch, caplog
) -> None:
    monkeypatch.setattr(starting, "_PATIENCE", 0.05)
    room.discord.ready = announce(1, 2)
    app = room.make_bot()
    heard = note(app)

    async with room.running(app):
        await come(room, 1)
        await fake_discord.until(lambda: heard)
        await come(room, 2)  # Too late, but it does not come twice.
        await settle(room, app)

    assert heard == [bot.Started(guild_ids=(1,))]
    assert "The bot starts without 1 of its servers" in caplog.text


def ready(*numbers: int, shard: tuple[int, int] | None = None) -> events.Ready:
    event = events.decode(
        "READY",
        b'{"user": {"id": "1"}, "session_id": "s", "guilds": [%s]}'
        % b",".join(b'{"id": "%d"}' % number for number in numbers),
    )
    assert isinstance(event, events.Ready)
    return events.Ready(
        user=event.user,
        session_id="s",
        guilds=event.guilds,
        shard=shard,
    )


def server(number: int) -> events.Event:
    return events.decode("GUILD_CREATE", b'{"id": "%d"}' % number)


def in_jumps(program) -> None:
    """Runs a program whose clock jumps to the next thing to do."""
    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())


def watch(*, connections: int = 1) -> tuple[starting.Arrivals, list[object]]:
    """Returns what watches the servers, and what it has said."""
    dispatcher = listeners.Dispatcher()
    heard: list[object] = []

    @dispatcher.listen
    async def on_start(event: bot.Started) -> None:
        heard.append(event.guild_ids)

    arrivals = starting.Arrivals(
        dispatcher, connections=connections, hears_servers=True
    )
    return arrivals, heard


def test_each_server_gives_the_others_more_time() -> None:
    async def program() -> None:
        arrivals, heard = watch()
        arrivals.look(ready(*range(1, 101)))
        for number in range(1, 100):
            await asyncio.sleep(9)
            arrivals.look(server(number))
        assert heard == []
        await asyncio.sleep(9)
        assert heard == []
        await asyncio.sleep(2)
        assert heard == [tuple(range(1, 100))]

    in_jumps(program)


def test_other_events_give_a_server_no_more_time() -> None:
    async def program() -> None:
        arrivals, heard = watch()
        arrivals.look(ready(1))
        for _ in range(12):
            await asyncio.sleep(1)
            arrivals.look(events.Resumed())
        assert heard == [()]

    in_jumps(program)


def test_a_new_session_before_the_start_counts_again() -> None:
    async def program() -> None:
        arrivals, heard = watch()
        arrivals.look(ready(1, 2))
        arrivals.look(server(1))
        # Somebody has removed the bot from the second one meanwhile.
        arrivals.look(ready(1))
        arrivals.look(server(1))
        await asyncio.sleep(0.1)
        assert heard == [(1,)]

    in_jumps(program)


def test_nobody_waits_for_a_shard_that_has_its_turn_later() -> None:
    async def program() -> None:
        arrivals, heard = watch(connections=2)
        arrivals.look(ready(1, shard=(0, 2)))
        await asyncio.sleep(60)
        arrivals.look(server(1))
        await asyncio.sleep(60)
        assert heard == []
        arrivals.look(ready(shard=(1, 2)))
        await asyncio.sleep(0.1)
        assert heard == [(1,)]

    in_jumps(program)


def test_a_bot_that_ends_says_nothing_any_more() -> None:
    async def program() -> None:
        arrivals, heard = watch()
        arrivals.look(ready(1))
        arrivals.close()
        await asyncio.sleep(60)
        assert heard == []

    in_jumps(program)


async def test_the_end_of_the_bot_stops_the_waiting(room) -> None:
    room.discord.ready = announce(1)
    app = room.make_bot()
    async with room.running(app):
        await fake_discord.until(lambda: app.is_connected)
        await settle(room, app)
        arrivals = app._lifetime._arrivals
        assert not arrivals._timeout.cancelled()

    assert arrivals._timeout.cancelled()


async def test_the_waiting_is_the_first_thing_that_ends(room) -> None:
    # Otherwise, a slow end would tell everybody that the bot is online.
    room.discord.ready = announce(1)
    app = room.make_bot()
    notes: list[bool] = []

    @app.every(hours=1, now=True)
    async def work() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            notes.append(app._lifetime._arrivals._timeout.cancelled())

    async with room.running(app):
        await fake_discord.until(lambda: app.is_connected)
        await settle(room, app)
        assert not app._lifetime._arrivals._timeout.cancelled()

    assert notes == [True]


async def test_it_comes_after_all_shards(room) -> None:
    room.discord.ready = announce(1)
    many = sharding.ShardedGateway(
        "fake-token",
        intents=intents.Intents.GUILDS,
        count=2,
        max_concurrency=2,
        url=room.discord.url,
    )
    app = room.make_bot(gateway_client=many)
    heard = note(app)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        await room.discord.find_session(0).send("GUILD_CREATE", {"id": "1"})
        await fake_discord.until(lambda: heard)

    assert heard == [bot.Started(guild_ids=(1,))]


async def test_every_style_hears_it(room) -> None:
    app = room.make_bot()
    heard: list[str] = []

    @app.listen(bot.Started)
    async def by_decorator(event: bot.Started) -> None:
        heard.append("decorator")

    class Marked(listeners.Listener):
        @listeners.listen
        async def start(self, event: bot.Started) -> None:
            heard.append("marked")

    class OneEvent(listeners.EventHandler[bot.Started]):
        event_type = bot.Started

        @override
        async def handle(self, event: bot.Started) -> None:
            heard.append("one class")

    async def plain(event: bot.Started) -> None:
        heard.append("plain")

    @app.listen
    async def everything(event: events.Event) -> None:
        heard.append(type(event).__name__)

    plugin = plugins.Plugin("some")

    @plugin.listen
    async def in_a_plugin(event: bot.Started) -> None:
        heard.append("plugin")

    late = plugins.Plugin("late")

    @late.listen
    async def too_late(event: bot.Started) -> None:
        heard.append("late")

    app.add_listener(Marked())
    app.add_listener(OneEvent())
    app.subscribe(bot.Started, plain)

    async def prepare() -> None:
        await app.plugins.load(plugin)

    async with room.running(app, prepare):
        await fake_discord.until(lambda: len(heard) >= 7)
        await app.plugins.load(late)
        await settle(room, app)

    assert sorted(heard) == sorted(
        [
            "Ready",
            "decorator",
            "marked",
            "one class",
            "plain",
            "plugin",
            "Started",
            "TypingStart",
        ]
    )


async def test_the_start_check_knows_it(room, caplog) -> None:
    caplog.set_level(logging.WARNING)
    app = room.make_bot(intents=intents.Intents(0))
    note(app)

    await app.check()

    assert caplog.records == []


async def test_a_cache_knows_the_servers_by_then(room) -> None:
    room.discord.ready = announce(1, 2)
    app = room.make_bot()
    memory = cache.Cache()
    found = []

    # This handler comes first, and still the cache is ready.
    @app.listen
    async def on_start(event: bot.Started) -> None:
        found.append([memory.guilds[each].name for each in event.guild_ids])

    app.add_listener(memory)

    async with room.running(app):
        await come(room, 1, 2)
        await fake_discord.until(lambda: found)

    assert found == [["Hall", "Hall"]]


def test_a_method_with_its_name_says_what_to_write() -> None:
    class Greeter(listeners.NamedListener):
        async def on_started(self, event) -> None: ...

    with pytest.raises(errors.ListenerError, match="mark it with @listeners"):
        listeners.Dispatcher().add_listener(Greeter())
