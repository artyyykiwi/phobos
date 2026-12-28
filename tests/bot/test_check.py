"""A test can look for the mistakes of a bot, without any network."""

import asyncio
from collections.abc import Callable

import pytest

from bot import bot_room
import fake_discord
from phobos import bot
from phobos import errors
from phobos import events
from phobos import intents
from phobos import plugins
from phobos import shared


class Database:
    """A shared value."""


async def forever() -> None:
    await asyncio.Event().wait()


async def test_a_good_bot_passes_and_nothing_connects(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    @app.command()
    async def coins(
        context: bot.Context, database: shared.Shared[Database]
    ) -> None:
        """Count your coins."""

    @app.every(seconds=0.001, now=True)
    async def tick() -> None:
        notes.append("tick")

    async def prepare() -> None:
        app.share(Database, Database())
        await app.plugins.load(bot_room.Noted("one", notes))
        app.spawn(forever())
        try:
            await app.rest.send_message(5, "hi")
        except errors.NotConnectedError:
            notes.append("prepared alone")

    # A module with an `app` can be checked by several tests.
    for _ in range(2):
        await app.check(prepare)
        assert notes == ["one loads", "prepared alone", "one unloads"]
        notes.clear()

    assert room.discord.connections == []
    assert room.api.calls == []
    assert not app.plugins.loaded
    # And after that, the bot can start.
    async with room.running(app, prepare):
        await fake_discord.until(lambda: app.is_connected)
    assert room.said() == ["hi"]
    with pytest.raises(errors.AlreadyUsedError):
        await app.check(prepare)


async def test_every_mistake_is_in_the_error(room) -> None:
    app = room.make_bot(intents=intents.Intents.GUILDS)

    @app.command()
    async def coins(
        context: bot.Context, database: shared.Shared[Database]
    ) -> None:
        """Count your coins."""

    @app.listen
    async def greet(event: events.GuildMemberAdd) -> None: ...

    with pytest.raises(errors.StartError) as caught:
        await app.check()

    assert "GUILD_MEMBERS" in str(caught.value)
    assert "no Database was shared" in str(caught.value)


async def test_a_mistake_in_what_was_prepared_is_found(room) -> None:
    app = room.make_bot()
    plugin = plugins.Plugin("coins")

    @plugin.command()
    async def coins(
        context: bot.Context, database: shared.Shared[Database]
    ) -> None:
        """Count your coins."""

    async def prepare() -> None:
        await app.plugins.load(plugin)

    with pytest.raises(errors.StartError, match="no Database was shared"):
        await app.check(prepare)
    assert not app.plugins.loaded


@pytest.mark.parametrize("way", ["returns", "waits"])
async def test_what_prepares_the_bot_can_stop_the_check(room, way) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes))
        if len(notes) < 4:
            app.stop()
            if way == "waits":
                await forever()

    async with asyncio.timeout(5):
        await app.check(prepare)
    assert notes == ["one loads", "one unloads"]
    task = asyncio.current_task()
    assert task is not None
    assert not task.cancelling()
    with pytest.raises(errors.NotConnectedError, match="has not started"):
        app.stop()

    # The next check has forgotten it, and so has the start.
    async with asyncio.timeout(5):
        await app.check(prepare)
        async with room.running(app, prepare) as running:
            await fake_discord.until(lambda: app.is_connected)
            app.stop()
            await asyncio.wait([running])
    assert notes == ["one loads", "one unloads"] * 3
    assert not running.cancelled()


async def test_a_stop_that_comes_too_late_never_ends_the_next_start(
    room, monkeypatch
) -> None:
    app = room.make_bot()
    late: list[Callable[[], object]] = []
    heard: list[object] = []

    @app.listen
    async def hear(event: events.TypingStart) -> None:
        heard.append(event)

    async def prepare() -> None:
        app.stop()  # As from a slow thread.

    with monkeypatch.context() as slow:
        loop = asyncio.get_running_loop()
        slow.setattr(loop, "call_soon_threadsafe", late.append)
        await app.check(prepare)
    (cancel,) = late

    async with room.running(app) as running:
        await fake_discord.until(lambda: app.is_connected)
        cancel()
        await room.discord.send(
            "TYPING_START", {"user_id": "1", "channel_id": "5", "timestamp": 1}
        )
        await fake_discord.until(lambda: heard or running.done())
        assert heard


async def test_a_cancel_of_the_check_is_never_hidden(room) -> None:
    app = room.make_bot()
    is_ready = asyncio.Event()

    async def prepare() -> None:
        is_ready.set()
        await forever()

    checking = asyncio.create_task(app.check(prepare))
    await is_ready.wait()
    app.stop()
    checking.cancel()
    await asyncio.wait([checking])

    assert checking.cancelled()


@pytest.mark.parametrize("way", ["prepare", "plugin"])
async def test_who_asks_discord_reads_that_nothing_connects(room, way) -> None:
    app = room.make_bot()
    plugin = plugins.Plugin("some")

    async def greet(_: object = None) -> None:
        await app.rest.send_message(5, "hi")

    plugin.when_loaded(greet)

    async def prepare() -> None:
        await (app.plugins.load(plugin) if way == "plugin" else greet())

    with pytest.raises(errors.PhobosError, match="not open") as caught:
        await app.check(prepare)
    (note,) = caught.value.__notes__
    assert note.startswith("app.check() does not connect to Discord")
    assert "errors.NotConnectedError" in note

    # Another mistake has nothing to do with it.
    async def fail() -> None:
        raise LookupError("no such file")

    with pytest.raises(LookupError) as other:
        await app.check(fail)
    assert not hasattr(other.value, "__notes__")


async def test_an_error_of_prepare_comes_out_and_cleans_up(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes))
        raise LookupError("no such file")

    with pytest.raises(LookupError, match="no such file"):
        await app.check(prepare)
    assert notes == ["one loads", "one unloads"]
    with pytest.raises(errors.StartError, match="must be a function"):
        await app.check(prepare())
