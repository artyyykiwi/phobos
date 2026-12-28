"""Timers of plugins get shared values, and start at the right moment."""

import asyncio
from collections.abc import Callable
import contextlib
import datetime
from typing import override

import pytest

import fake_discord
from phobos import errors
from phobos import listeners
from phobos import plugins
from phobos import shared
from phobos import tasks
from plugins import plugin_room

SOON = datetime.timedelta(milliseconds=1)
HOUR = datetime.timedelta(hours=1)
LATER = datetime.time(9, tzinfo=datetime.UTC)


class Database:
    """A shared value."""


class AtOnce(tasks.Every):
    """A rule of your own."""

    def __init__(self) -> None:
        super().__init__(HOUR, now=True)


Notes = list[object]


def by_function(style: str, notes: Notes) -> plugins.Plugin:
    """Builds a plugin with a decorator."""
    plugin = plugins.Plugin("some")

    async def remind(database: shared.Shared[Database]) -> None:
        notes.append(database)

    if style == "every":
        plugin.every(hours=1, now=True)(remind)
    else:
        plugin.scheduled(AtOnce())(remind)
    return plugin


class Marked(plugins.Plugin):
    """Has a method with a mark."""

    name = "some"

    def __init__(self, notes: Notes) -> None:
        super().__init__()
        self.notes = notes

    @tasks.every(hours=1, now=True)
    async def remind(self, database: shared.Shared[Database]) -> None:
        self.notes.append(database)


class Scoped(plugins.Plugin):
    """Starts its timer with the scope."""

    name = "some"

    def __init__(self, notes: Notes) -> None:
        super().__init__()
        self.notes = notes

    async def remind(self, *, database: shared.Shared[Database]) -> None:
        self.notes.append(database)

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        scope.every(hours=1, now=True)(self.remind)


BUILDERS: dict[str, Callable[[Notes], plugins.Plugin]] = {
    "every": lambda notes: by_function("every", notes),
    "scheduled": lambda notes: by_function("scheduled", notes),
    "class": Marked,
    "scope": Scoped,
}


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS)
async def test_a_timer_gets_what_is_shared(room, build) -> None:
    database, notes = Database(), []
    room.dispatcher.shared.put(Database, database)
    plugin = build(notes)

    for count in (1, 2):  # A plugin can load again.
        await room.plugins.load(plugin)
        await fake_discord.until(lambda count=count: len(notes) == count)
        assert room.plugins.list_missing() == []
        await room.plugins.unload("some")

    assert notes == [database, database]


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS)
async def test_a_missing_value_is_found_before_the_first_run(
    room, build
) -> None:
    await room.plugins.load(build([]))

    (sentence,) = room.plugins.list_missing()
    assert "remind wants 'database', but no Database was shared" in sentence
    await room.plugins.unload("some")
    assert room.plugins.list_missing() == []


async def test_a_daily_timer_can_ask_too(room) -> None:
    plugin = plugins.Plugin("some")

    @plugin.daily(LATER)
    async def remind(database: shared.Shared[Database]) -> None: ...

    await room.plugins.load(plugin)
    assert len(room.plugins.list_missing()) == 1


async def test_a_value_is_new_for_each_run_and_closes_after_it(room) -> None:
    notes: list[str] = []

    @contextlib.asynccontextmanager
    async def open_database():
        notes.append("open")
        yield Database()
        notes.append("close")

    room.dispatcher.shared.put_opener(Database, open_database)
    plugin = plugins.Plugin("some")

    @plugin.every(SOON)
    async def remind(database: shared.Shared[Database]) -> None:
        notes.append("run")

    await room.plugins.load(plugin)
    await fake_discord.until(lambda: len(notes) >= 6)
    await room.plugins.unload("some")
    assert notes[:6] == ["open", "run", "close"] * 2


async def test_a_value_that_nobody_shares_is_in_the_log(room, caplog) -> None:
    await room.plugins.load(by_function("every", []))
    await fake_discord.until(lambda: "remind failed" in caplog.text)

    assert "No Database was shared" in caplog.text


async def test_without_any_place_for_values_the_plugin_does_not_load() -> None:
    async with plugins.PluginManager() as manager:
        with pytest.raises(errors.PluginError, match=r"dispatcher=\.\.\."):
            await manager.load(by_function("every", []))
        assert not manager.loaded


async def test_a_timer_of_your_own_can_ask(room) -> None:
    database, notes = Database(), []
    room.dispatcher.shared.put(Database, database)

    async def remind(database: shared.Shared[Database]) -> None:
        notes.append(database)

    timer = plugins.SharedTimer(tasks.Every(HOUR, now=True), remind)
    assert timer.name.endswith("remind")
    assert timer.needs == {"database": Database}
    plugin = plugins.Plugin("some")
    remove = plugin.add_timer(timer)
    await room.plugins.load(plugin)
    await fake_discord.until(lambda: notes)
    assert notes == [database]

    remove()
    await fake_discord.until(lambda: not timer.is_running)


# What a timer cannot ask for


def test_what_nobody_can_give_says_what_to_write() -> None:
    plugin = plugins.Plugin("some")

    async def remind(database: Database) -> None: ...

    with pytest.raises(ValueError, match="cannot be a timer, because") as one:
        plugin.every(HOUR)(remind)
    assert "it asks for 'database', but Phobos passes in" in str(one.value)
    assert "write shared.Shared[...] around its type" in str(one.value)

    async def both(database: shared.Shared[Database], more: int) -> None: ...

    with pytest.raises(errors.SignatureError, match="nothing fills 'more'"):
        plugin.every(HOUR)(both)

    async def usual(database: shared.Shared[Database] = None) -> None: ...

    with pytest.raises(errors.SignatureError, match="cannot have a default"):
        plugin.every(HOUR)(usual)

    async def hidden(database: "shared.Shared[Hidden]") -> None: ...  # noqa: F821

    with pytest.raises(errors.SignatureError, match="under TYPE_CHECKING"):
        plugin.every(HOUR)(hidden)


async def test_a_function_that_needs_nothing_stays_as_it_was(room) -> None:
    notes: list[str] = []
    plugin = plugins.Plugin("some")

    @plugin.every(hours=1, now=True)
    async def work(kind: "Hidden" = "usual") -> None:  # noqa: F821
        notes.append(kind)

    await room.plugins.load(plugin)
    await fake_discord.until(lambda: notes)
    assert notes == ["usual"]


def test_without_a_plugin_a_mark_gets_no_shared_value() -> None:
    with pytest.raises(ValueError, match=r"remind cannot be a timer.*'data"):
        tasks.find_timers(Marked([]))


# When they start


def make_manager(room, **settings) -> plugins.PluginManager:
    return plugins.PluginManager(dispatcher=room.dispatcher, **settings)


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS)
async def test_timers_wait_until_somebody_starts_them(room, build) -> None:
    notes: Notes = []
    room.dispatcher.shared.put(Database, Database())
    async with make_manager(room, hold_timers=True) as manager:
        await manager.load(build(notes))
        await plugin_room.settle()
        assert notes == []
        manager.start_timers()
        manager.start_timers()  # A second call changes nothing.
        await fake_discord.until(lambda: notes)
        await manager.unload("some")

        # What loads now starts at once.
        await manager.load(build(notes))
        await fake_discord.until(lambda: len(notes) == 2)


async def test_a_timer_that_never_started_ends_with_its_plugin(
    room, caplog
) -> None:
    before = plugin_room.own_tasks()
    notes: Notes = []
    manager = make_manager(room, hold_timers=True)
    async with manager:
        await manager.load(by_function("every", notes))
        await plugin_room.settle()

    assert plugin_room.own_tasks() == before
    assert notes == []
    assert not caplog.records


def test_a_manager_that_holds_timers_works_in_a_second_loop(caplog) -> None:
    notes: Notes = []
    dispatcher = listeners.Dispatcher()
    dispatcher.shared.put(Database, Database())
    manager = plugins.PluginManager(dispatcher=dispatcher, hold_timers=True)

    async def load(*, starts: bool) -> None:
        async with manager:
            await manager.load(by_function("every", notes))
            await plugin_room.settle()
            if starts:
                manager.start_timers()
                await fake_discord.until(lambda: notes)

    asyncio.run(load(starts=False))
    assert notes == []
    asyncio.run(load(starts=True))
    assert len(notes) == 1
    assert not caplog.records
