"""The timers of a bot and of its plugins, from the check to the end."""

import asyncio
import datetime
from typing import Any

import pytest

from bot import bot_room
import fake_discord
from phobos import bot
from phobos import errors
from phobos import plugins
from phobos import restful
from phobos import shared
from phobos import tasks

HOUR = datetime.timedelta(hours=1)


class Database:
    """A shared value."""


def add_timer(place: plugins.FeatureHolder, notes: list[Any]) -> None:
    """Adds a timer that writes a message at once."""

    @place.every(hours=1, now=True)
    async def hello(rest: shared.Shared[restful.RESTClient]) -> None:
        notes.append("hello")
        await rest.send_message(5, "I am online!")


class News(plugins.Plugin):
    """Has a marked method."""

    name = "news"

    def __init__(self, notes: list[Any]) -> None:
        super().__init__()
        self.notes = notes

    @tasks.every(hours=1, now=True)
    async def hello(self, rest: shared.Shared[restful.RESTClient]) -> None:
        self.notes.append("hello")
        await rest.send_message(5, "I am online!")


def build(app: bot.Bot, style: str, notes: list[Any]):
    """Returns what prepares a bot with such a timer in it."""
    plugin = News(notes) if style == "class" else plugins.Plugin("news")
    if style == "plugin":
        add_timer(plugin, notes)
    if style == "bot":
        add_timer(app, notes)
    if style == "scope":

        @plugin.when_loaded
        async def load(scope: plugins.Scope) -> None:
            add_timer(scope, notes)

    async def prepare() -> None:
        await app.plugins.load(plugin)
        for _ in range(20):  # Such as a database that opens.
            await asyncio.sleep(0)
        notes.append("prepared")

    return prepare


STYLES = pytest.mark.parametrize("style", ["bot", "plugin", "class", "scope"])


@STYLES
async def test_no_timer_runs_before_the_check(room, style) -> None:
    app = room.make_bot()
    notes: list[Any] = []
    prepare = build(app, style, notes)

    await app.check(prepare)
    assert notes == ["prepared"]
    assert room.api.calls == []

    async with room.running(app, prepare):
        await fake_discord.until(room.said)
    assert notes == ["prepared", "prepared", "hello"]
    assert room.said() == ["I am online!"]


@STYLES
async def test_a_bot_that_does_not_start_runs_no_timer(room, style) -> None:
    app = room.make_bot()
    notes: list[Any] = []
    prepare = build(app, style, notes)

    @app.command()
    async def coins(
        context: bot.Context, database: shared.Shared[Database]
    ) -> None:
        """Count your coins."""

    with pytest.raises(errors.StartError, match="no Database was shared"):
        await app.start(prepare)
    assert notes == ["prepared"]
    assert room.api.calls == []


async def test_a_plugin_that_loads_later_starts_its_timers(room) -> None:
    app = room.make_bot()
    async with room.running(app):
        await app.plugins.load(News([]))
        await fake_discord.until(room.said)


async def test_what_a_timer_misses_stops_the_bot(room) -> None:
    app = room.make_bot()

    @app.daily(datetime.time(9, tzinfo=datetime.UTC))
    async def by_bot(database: shared.Shared[Database]) -> None: ...

    plugin = plugins.Plugin("some")

    @plugin.scheduled(tasks.Every(HOUR))
    async def by_plugin(database: shared.Shared[Database]) -> None: ...

    async def prepare() -> None:
        await app.plugins.load(plugin)

    with pytest.raises(errors.StartError) as caught:
        await app.check(prepare)
    assert caught.value.problems == tuple(
        f"{name} wants 'database', but no Database was shared. Call "
        "share(Database, ...) first."
        for name in ("by_bot", "by_plugin")
    )

    app.share(Database, Database())
    await app.check(prepare)


async def test_a_timer_that_comes_later_is_checked_too(room, caplog) -> None:
    app = room.make_bot()

    async def remind(database: shared.Shared[Database]) -> None: ...

    async with room.running(app):
        await fake_discord.until(lambda: app.is_connected)
        remove = app.add_timer(plugins.SharedTimer(tasks.Every(HOUR), remind))
        assert "remind wants 'database', but no Database" in caplog.text
        caplog.clear()
        remove()
        app.every(bot_room.SOON)(print_nothing)
        assert not caplog.records


async def print_nothing() -> None: ...
