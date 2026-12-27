"""Everything in the scope of a plugin ends together with it."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import datetime
import gc
import inspect
import json
import sys
from typing import override
import weakref

import pytest

import fake_discord
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import plugins
from phobos import tasks
from plugins import plugin_room

SOON = datetime.timedelta(milliseconds=2)


@contextlib.asynccontextmanager
async def note(notes: list, name: str) -> AsyncGenerator[str]:
    """Something that says when it opens, and how it closes."""
    notes.append(f"+{name}")
    try:
        yield name
    except BaseException as error:
        notes.append(f"{type(error).__name__} in {name}")
        raise
    finally:
        notes.append(f"-{name}")


@contextlib.asynccontextmanager
async def breaks(text: str) -> AsyncGenerator[None]:
    yield
    raise RuntimeError(text)


async def load(room, name: str = "some") -> plugins.Scope:
    """Loads a plugin, and returns its scope."""
    scopes = []
    plugin = plugins.Plugin(name)

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        scopes.append(scope)

    await room.plugins.load(plugin)
    return scopes[0]


async def test_everything_closes_in_reverse_order(room) -> None:
    async def job() -> None:
        async with note(room.notes, "job"):
            await asyncio.Event().wait()

    scope = await load(room)
    assert await scope.enter(note(room.notes, "first")) == "first"
    scope.spawn(job())
    await plugin_room.settle()
    with note_now(room.notes, "last") as last:
        assert await scope.enter(last) == "sync"
    room.notes.clear()

    await room.plugins.unload("some")
    assert room.notes == ["-last", "CancelledError in job", "-job", "-first"]


@contextlib.contextmanager
def note_now(notes: list, name: str):
    """Gives a context manager for `with`, not for `async with`."""

    @contextlib.contextmanager
    def inner():
        yield "sync"
        notes.append(f"-{name}")

    yield inner()


async def test_the_log_names_what_a_plugin_closes(room, caplog) -> None:
    caplog.set_level("DEBUG")
    scope = await load(room)
    await scope.enter(note(room.notes, "first"))
    await scope.enter(contextlib.nullcontext())

    await room.plugins.unload("some")

    closing = [text for text in caplog.messages if " closes " in text]
    assert closing == [
        "The plugin 'some' closes its running work",
        "The plugin 'some' closes nullcontext",
        "The plugin 'some' closes note",
    ]


async def test_one_failing_step_does_not_stop_the_others(room, caplog) -> None:
    async def stubborn() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            raise RuntimeError("bad job")

    scope = await load(room)
    await scope.enter(note(room.notes, "first"))
    await scope.enter(breaks("bad close"))
    scope.spawn(stubborn())
    await scope.enter(note(room.notes, "second"))
    await scope.enter(breaks("worse close"))
    await plugin_room.settle()

    await room.plugins.unload("some")

    assert room.notes == ["+first", "+second", "-second", "-first"]
    found = [str(one.exc_info[1]) for one in caplog.records]
    assert found == ["worse close", "bad job", "bad close"]
    assert "'some'" in caplog.text
    assert room.leftovers() == []


async def test_a_failing_registry_does_not_stop_the_others(
    room, caplog
) -> None:
    class Broken(listeners.Dispatcher):
        @override
        def add(self, handler):
            def remove() -> None:
                raise RuntimeError("bad remover")

            super().add(handler)
            return remove

    plugin = Slow(room.notes)
    manager = plugins.PluginManager(
        dispatcher=Broken(), commands=room.commands, components=room.components
    )
    await manager.load(plugin)
    await manager.unload("slow")

    assert "The plugin 'slow' could not remove something" in caplog.text
    assert "bad remover" in caplog.text
    assert room.notes == ["+database", "-database"]
    assert room.leftovers() == []


async def test_a_failure_while_loading_reaches_what_is_open(room) -> None:
    plugin = plugins.Plugin("bank")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(note(room.notes, "transaction"))
        raise ZeroDivisionError

    with pytest.raises(errors.PluginError, match="ZeroDivisionError"):
        await room.plugins.load(plugin)

    # A transaction must see it, or it would keep half of the work.
    assert room.notes == [
        "+transaction",
        "ZeroDivisionError in transaction",
        "-transaction",
    ]


async def test_each_thing_can_leave_early(room) -> None:
    scope = await load(room)
    heard = []

    @scope.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        heard.append(event.content)

    @commands.command()
    async def ping(context: interactions.Context) -> None:
        """Ping."""

    @scope.every(SOON)
    async def tick() -> None:
        heard.append("tick")

    timer = tasks.Timer(tasks.Every(SOON), tick)
    remove_all = [
        scope.subscribe(events.MessageCreate, hear),
        scope.add(ping),
        scope.add_timer(timer),
    ]
    await room.say("one")
    assert heard.count("one") == 2
    await fake_discord.until(lambda: timer.is_running)

    for remove in (*remove_all, *remove_all):  # A second call is fine.
        remove()
    await fake_discord.until(lambda: not timer.is_running)
    await room.say("two")
    assert heard.count("two") == 1
    scope.add(ping)  # The name is free again.


async def test_what_ends_early_is_forgotten(room) -> None:
    class Big:
        """Something that must not stay in memory."""

    scope = await load(room)
    big = Big()
    gone = weakref.ref(big)

    async def job(_big: Big) -> None: ...

    async def tick(_big: Big = big) -> None: ...

    scope.spawn(job(big))
    remove = scope.add_timer(tasks.Timer(tasks.Every(SOON), tick))
    await plugin_room.settle()
    remove()
    scope.subscribe(events.MessageCreate, tick_event(big))()
    del big, tick, remove

    def is_gone() -> bool:
        gc.collect()
        return gone() is None

    await fake_discord.until(is_gone)


def tick_event(big: object) -> listeners.HandlerFunction:
    async def tick(event: events.MessageCreate) -> None:
        _ = big

    return tick


@pytest.mark.parametrize("way", ["job", "timer"])
async def test_what_you_stop_early_may_still_clean_up(room, way) -> None:
    async def work() -> None:
        room.notes.append("starts")
        try:
            await asyncio.Event().wait()
        finally:
            # A second cancel would cut this off.
            room.notes.append("cleans")
            await may_end.wait()
            room.notes.append("clean")

    may_end = asyncio.Event()
    scope = await load(room)
    await scope.enter(note(room.notes, "database"))
    if way == "job":
        stop = scope.spawn(work()).cancel
    else:
        stop = scope.add_timer(tasks.Timer(tasks.Every(SOON), work))
    await fake_discord.until(lambda: "starts" in room.notes)
    stop()
    await fake_discord.until(lambda: "cleans" in room.notes)
    if way == "timer":
        stop()

    unloading = asyncio.create_task(room.plugins.unload("some"))
    await plugin_room.settle()
    may_end.set()
    await unloading
    assert room.notes[1:] == ["starts", "cleans", "clean", "-database"]


async def test_a_job_that_fails_is_logged_and_stops_nothing(
    room, caplog
) -> None:
    async def fails() -> None:
        raise RuntimeError("no signal")

    async def works() -> int:
        await plugin_room.settle()
        return 5

    scope = await load(room)
    scope.spawn(fails(), name="the radio")
    assert await scope.spawn(works()) == 5

    [line] = caplog.records
    assert line.getMessage() == "The job the radio failed"
    assert "no signal" in caplog.text
    assert list(room.plugins.loaded) == ["some"]


async def test_a_job_that_waits_for_a_cancelled_task_is_logged(
    room, caplog
) -> None:
    other = asyncio.create_task(asyncio.Event().wait())

    async def waits() -> None:
        await other

    scope = await load(room)
    job = scope.spawn(waits())
    await plugin_room.settle()
    other.cancel()
    await asyncio.wait([job])
    await plugin_room.settle()

    assert "waits ended, because it waited for something" in caplog.text


async def test_a_job_that_you_cancel_is_no_error(room, caplog) -> None:
    scope = await load(room)
    job = scope.spawn(asyncio.Event().wait())
    await plugin_room.settle()
    job.cancel()
    await asyncio.wait([job])
    await room.plugins.unload("some")
    assert caplog.records == []


@pytest.mark.parametrize("way", ["job", "timer"])
async def test_what_hangs_while_it_cleans_up_ends_too(
    room, way, caplog
) -> None:
    async def work() -> None:
        room.notes.append("starts")
        try:
            await asyncio.Event().wait()
        finally:
            room.notes.append("hangs")
            await asyncio.Event().wait()  # Such as a dead connection.

    plugin = plugins.Plugin("some")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        if way == "job":
            scope.spawn(work())
        else:
            scope.add_timer(tasks.Timer(tasks.Every(SOON), work))

    before = plugin_room.own_tasks()
    manager = plugins.PluginManager(patience=0.2)
    await manager.load(plugin)
    await fake_discord.until(lambda: "starts" in room.notes)
    async with asyncio.timeout(3):
        await manager.unload("some")

    assert room.notes == ["starts", "hangs"]
    assert plugin_room.own_tasks() == before
    [line] = caplog.records
    assert "work did not clean up in time" in line.getMessage()


async def test_a_job_stops_also_while_a_timeout_in_it_ends(
    room, caplog
) -> None:
    async def ask() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            room.notes.append("hangs up")
            await may_go_on.wait()
            await asyncio.sleep(0.02)

    async def watch() -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0.03):
                    await ask()

    may_go_on = asyncio.Event()
    scope = await load(room)
    scope.spawn(watch())
    await fake_discord.until(lambda: room.notes)
    unloading = asyncio.create_task(room.plugins.unload("some"))
    await plugin_room.settle()

    may_go_on.set()
    async with asyncio.timeout(2):  # Less than its patience.
        await unloading
    assert caplog.records == []


async def test_a_job_that_takes_back_the_cancel_can_still_clean_up(
    room, caplog
) -> None:
    async def watch() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Python's own pages say so, for those who go on after it.
            asyncio.current_task().uncancel()
            await asyncio.sleep(0.3)
            room.notes.append("saved")

    scope = await load(room)
    scope.spawn(watch())
    await plugin_room.settle()
    await room.plugins.unload("some")

    assert room.notes == ["saved"]
    assert caplog.records == []


def test_a_job_cannot_hide_behind_its_own_rhythm(caplog) -> None:
    async def ask() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0.02)

    async def watch() -> None:
        while True:  # It starts again every 0.05 seconds.
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0.03):
                    await ask()

    async def program() -> None:
        plugin = plugins.Plugin("some")

        @plugin.when_loaded
        async def prepare(scope: plugins.Scope) -> None:
            scope.spawn(watch())

        async with plugins.PluginManager() as manager:
            await manager.load(plugin)
            await asyncio.sleep(0.04)

    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())

    # It had to be cancelled only once.
    assert caplog.records == []


async def test_no_kind_of_error_stops_the_closing(room, caplog) -> None:
    @contextlib.asynccontextmanager
    async def explodes() -> AsyncGenerator[None]:
        yield
        raise BaseExceptionGroup("all of it", [asyncio.CancelledError()])

    scope = await load(room)
    await scope.enter(note(room.notes, "first"))
    await scope.enter(explodes())
    await room.plugins.unload("some")

    assert room.notes == ["+first", "-first"]
    [line] = caplog.records
    assert "could not close explodes" in line.getMessage()


async def test_an_exit_waits_until_everything_is_closed() -> None:
    notes = []

    @contextlib.asynccontextmanager
    async def leaves() -> AsyncGenerator[None]:
        yield
        sys.exit("bye")

    async def main() -> None:
        plugin = plugins.Plugin("some")

        @plugin.when_loaded
        async def prepare(scope: plugins.Scope) -> None:
            await scope.enter(note(notes, "first"))
            await scope.enter(leaves())

        manager = plugins.PluginManager()
        await manager.load(plugin)
        await manager.unload("some")

    def run() -> str:
        with pytest.raises(SystemExit) as caught:
            asyncio.run(main())
        return str(caught.value)

    assert await asyncio.to_thread(run) == "bye"
    assert notes == ["+first", "-first"]


async def test_a_closed_scope_takes_nothing_new(room) -> None:
    scope = await load(room)
    await room.plugins.unload("some")
    ping = commands.command("ping", "Ping")(answer)
    again = components.button("again", "Again", components.Empty)(click)

    async def tick() -> None: ...

    job = tick()
    for start in (
        lambda: scope.subscribe(events.MessageCreate, tick_event(1)),
        lambda: scope.add(ping),
        lambda: scope.add_component(again),
        lambda: scope.add_timer(tasks.Timer(tasks.Every(SOON), tick)),
        lambda: scope.spawn(job),
    ):
        with pytest.raises(errors.PluginError, match="is not loaded any more"):
            start()
    with pytest.raises(errors.PluginError, match="'some' is not loaded any"):
        await scope.enter(note(room.notes, "late"))
    # Or Python would warn that nobody waited for it.
    assert inspect.getcoroutinestate(job) == inspect.CORO_CLOSED
    assert room.notes == []
    assert room.leftovers() == []


async def answer(context: interactions.Context) -> None: ...


async def click(context: interactions.Context, state) -> None: ...


async def test_what_opens_too_late_is_closed_at_once(room) -> None:
    @contextlib.asynccontextmanager
    async def slow() -> AsyncGenerator[None]:
        await may_open.wait()
        async with note(room.notes, "slow"):
            yield

    may_open = asyncio.Event()
    scope = await load(room)
    opening = asyncio.create_task(scope.enter(slow()))
    await plugin_room.settle()
    await room.plugins.unload("some")
    may_open.set()

    with pytest.raises(errors.PluginError):
        await opening
    assert room.notes == ["+slow", "PluginError in slow", "-slow"]


# What people do at the moment of the unloading.


class Slow(plugins.Plugin):
    """All that people do waits until the test lets it go."""

    name = "slow"

    def __init__(self, notes: list) -> None:
        self.notes = notes
        self.may_end = asyncio.Event()

    async def on_load(self, scope: plugins.Scope) -> None:
        await scope.enter(note(self.notes, "database"))

    async def work(self, name: str) -> None:
        async with note(self.notes, name):
            await self.may_end.wait()

    @listeners.listen(events.MessageCreate)
    async def hear(self, event: events.MessageCreate) -> None:
        await self.work("handler")

    def provide_commands(self) -> list[commands.AnyCommand]:
        @commands.command()
        async def slow(context: interactions.Context) -> None:
            """Takes its time."""
            await self.work("command")
            await context.respond("Done")

        @commands.command()
        async def quick(context: interactions.Context) -> None:
            """Sends a button."""
            row = layouts.row(self.button.build(components.Empty()))
            await context.respond("Quick", components=[row])

        return [slow, quick]

    def provide_components(self) -> list[components.Component]:
        @components.button("wait", "Wait", components.Empty)
        async def wait(context: interactions.Context, state) -> None:
            await self.work("click")

        self.button = wait
        return [wait]


async def start_all(room) -> None:
    """Starts a command, a click and a handler that do not end."""
    message = await room.use("quick")
    room.send("MESSAGE_CREATE", room.ada.write("hi"))
    room.send("INTERACTION_CREATE", room.ada.press("Wait", message))
    room.send("INTERACTION_CREATE", room.ada.use("slow"))
    await fake_discord.until(lambda: len(room.notes) == 4)


async def test_what_runs_may_finish_before_anything_closes(room) -> None:
    plugin = Slow(room.notes)
    await room.plugins.load(plugin)
    await start_all(room)

    unloading = asyncio.create_task(room.plugins.unload("slow"))
    await plugin_room.settle()
    room.send("MESSAGE_CREATE", room.ada.write("too late"))
    await plugin_room.settle()
    assert sorted(room.notes[1:]) == ["+click", "+command", "+handler"]
    assert room.leftovers() == []

    plugin.may_end.set()
    async with asyncio.timeout(2):  # Less than its patience.
        await unloading
    await room.dispatcher.finish()
    assert room.notes[-1] == "-database"
    assert sorted(room.notes[4:7]) == ["-click", "-command", "-handler"]
    assert room.ada.answer["message"]["content"] == "Done"


async def test_what_takes_too_long_is_stopped(room, caplog) -> None:
    manager = plugins.PluginManager(
        dispatcher=room.dispatcher,
        commands=room.commands,
        components=room.components,
        patience=0.01,
    )
    await manager.load(Slow(room.notes))
    await start_all(room)

    await manager.unload("slow")

    assert room.notes[-1] == "-database"
    for name in ("handler", "command", "click"):
        assert f"CancelledError in {name}" in room.notes
    assert caplog.text.count("It was stopped") == 3
    await room.dispatcher.finish()


async def test_what_ignores_the_stop_does_not_block_the_unloading(
    room, caplog
) -> None:
    may_end = asyncio.Event()
    plugin = plugins.Plugin("stubborn")

    @plugin.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        while not may_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await may_end.wait()

    async def job() -> None:
        while not may_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await may_end.wait()

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(note(room.notes, "database"))
        scope.spawn(job())

    manager = plugins.PluginManager(dispatcher=room.dispatcher, patience=0.01)
    await manager.load(plugin)
    room.send("MESSAGE_CREATE", room.ada.write("hi"))
    await plugin_room.settle()

    async with asyncio.timeout(5):
        await manager.unload("stubborn")
    may_end.set()  # Or the test itself could not end.
    await room.dispatcher.finish()

    assert room.notes[-1] == "-database"
    problems = [
        one.getMessage() for one in caplog.records if one.levelname == "ERROR"
    ]
    assert len(problems) == 2
    assert "hear" in problems[0]
    assert "still runs" in problems[0]
    assert "job" in problems[1]


@pytest.mark.parametrize("way", ["command", "button", "handler"])
async def test_a_plugin_can_unload_itself(room, caplog, way) -> None:
    plugin = plugins.Plugin("admin")

    async def leave() -> None:
        async with asyncio.timeout(2):  # Less than its own patience.
            await room.plugins.unload("admin")
        room.notes.append("goodbye")

    @plugin.command()
    async def off(context: interactions.Context) -> None:
        """Turn this off."""
        if way == "command":
            await leave()
        row = layouts.row(sure.build(components.Empty()))
        await context.respond("Sure?", components=[row])

    @plugin.button("sure", "Sure", components.Empty)
    async def sure(context: interactions.Context, state) -> None:
        await leave()

    @plugin.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        await leave()

    await room.plugins.load(plugin)
    if way == "handler":
        await room.say("bye")
    else:
        message = await room.use("off")
        assert message["content"] == "Sure?"  # It goes on to its end.
        if way == "button":
            await room.press("Sure", message)

    assert room.notes == ["goodbye"]
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []
    assert caplog.records == []


async def test_who_unloads_its_own_plugin_is_not_stopped(room) -> None:
    plugin = plugins.Plugin("admin")
    manager = plugins.PluginManager(dispatcher=room.dispatcher, patience=0.01)

    @plugin.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        async with note(room.notes, event.content):
            if event.content == "wait":
                await asyncio.Event().wait()
            await manager.unload("admin")
            await plugin_room.settle()

    await manager.load(plugin)
    room.send("MESSAGE_CREATE", room.ada.write("wait"))
    await room.say("off")

    assert room.notes == [
        *("+wait", "+off", "CancelledError in wait", "-wait", "-off")
    ]


async def test_a_command_that_only_starts_the_unloading_may_finish(
    room,
) -> None:
    plugin = plugins.Plugin("admin")
    unloading = []

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(note(room.notes, "database"))

    @plugin.command()
    async def off(context: interactions.Context) -> None:
        """Turn this off."""
        # It does not wait for this task, so the manager waits for it.
        unloading.append(asyncio.create_task(room.plugins.unload("admin")))
        await plugin_room.settle()
        await context.respond("Goodbye")
        room.notes.append("goodbye")

    await room.plugins.load(plugin)
    assert (await room.use("off"))["content"] == "Goodbye"
    await unloading[0]
    assert room.notes == ["+database", "goodbye", "-database"]


async def test_a_command_that_comes_too_late_is_refused(room) -> None:
    @hooks.hook
    async def slow(context: interactions.Context) -> AsyncGenerator[None]:
        room.notes.append("hook")
        await may_go_on.wait()
        yield

    may_go_on = asyncio.Event()
    registry = commands.CommandRegistry(room.rest, hooks=[slow])
    manager = plugins.PluginManager(commands=registry)
    plugin = plugins.Plugin("ping")

    @plugin.command()
    async def ping(context: interactions.Context) -> None:
        """Ping."""
        room.notes.append("ping")

    await manager.load(plugin)
    await room.rest.set_commands(9, registry.payload())
    raw = json.dumps(room.ada.use("ping")).encode()
    event = events.decode("INTERACTION_CREATE", raw)
    using = asyncio.create_task(registry.handle(event))
    await fake_discord.until(lambda: room.notes == ["hook"])
    await manager.unload("ping")
    may_go_on.set()
    await using

    assert room.notes == ["hook"]
    message = room.ada.answer["message"]
    assert message["content"] == "This was just turned off. Please try again."


async def test_a_plugin_can_unload_itself_from_a_job(room) -> None:
    before = plugin_room.own_tasks()
    scope = await load(room)
    await scope.enter(note(room.notes, "database"))
    job = scope.spawn(room.plugins.unload("some"))
    async with asyncio.timeout(2):
        await asyncio.wait([job])

    assert room.notes == ["+database", "-database"]
    assert dict(room.plugins.loaded) == {}
    assert plugin_room.own_tasks() == before


async def test_a_cancel_while_unloading_still_undoes_everything(room) -> None:
    before = plugin_room.own_tasks()
    plugin = Slow(room.notes)
    await room.plugins.load(plugin)
    await start_all(room)
    unloading = asyncio.create_task(room.plugins.unload("slow"))
    await plugin_room.settle()

    unloading.cancel()
    await asyncio.wait([unloading])

    # Nothing waits any longer, but the database still closes last.
    assert unloading.cancelled()
    assert room.notes[-1] == "-database"
    for name in ("handler", "command", "click"):
        assert room.notes.count(f"CancelledError in {name}") == 1
    await room.dispatcher.finish()
    assert plugin_room.own_tasks() == before
    assert dict(room.plugins.loaded) == {}


async def test_a_cancel_does_not_stop_anything_twice(room, caplog) -> None:
    may_end = asyncio.Event()
    plugin = plugins.Plugin("some")

    @plugin.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            room.notes.append("cleans")
            await may_end.wait()
            room.notes.append("clean")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(note(room.notes, "database"))

    manager = plugins.PluginManager(dispatcher=room.dispatcher, patience=1)
    await manager.load(plugin)
    room.send("MESSAGE_CREATE", room.ada.write("hi"))
    await plugin_room.settle()
    unloading = asyncio.create_task(manager.unload("some"))
    await fake_discord.until(lambda: "cleans" in room.notes)
    unloading.cancel()
    await plugin_room.settle()
    may_end.set()
    await asyncio.wait([unloading])

    assert unloading.cancelled()
    assert room.notes == ["+database", "cleans", "clean", "-database"]
    assert caplog.text.count("It was stopped") == 1
    assert "could not close" not in caplog.text


async def test_one_cancel_ends_every_step_that_hangs(room) -> None:
    @contextlib.asynccontextmanager
    async def hangs(name: str) -> AsyncGenerator[None]:
        yield
        room.notes.append(name)
        await asyncio.Event().wait()

    plugin = plugins.Plugin("some")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(note(room.notes, "database"))
        await scope.enter(hangs("one"))
        await scope.enter(hangs("two"))

    manager = plugins.PluginManager(patience=0.01)
    await manager.load(plugin)
    async with asyncio.timeout(3):
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01):
                await manager.unload("some")
    assert room.notes == ["+database", "two", "one", "-database"]


async def test_what_opens_in_on_load_closes_in_the_same_task(room) -> None:
    @contextlib.asynccontextmanager
    async def picky() -> AsyncGenerator[None]:
        # Some libraries insist on this.
        async with asyncio.timeout(60), asyncio.TaskGroup():
            task = asyncio.current_task()
            yield
            room.notes.append(asyncio.current_task() is task)

    plugin = plugins.Plugin("picky")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(picky())

    await room.plugins.load(plugin)
    await asyncio.create_task(room.plugins.unload("picky"))
    assert room.notes == [True]


async def test_the_end_of_the_event_loop_closes_everything() -> None:
    notes = []

    async def main() -> None:
        plugin = plugins.Plugin("some")

        @plugin.when_loaded
        async def prepare(scope: plugins.Scope) -> None:
            await scope.enter(note(notes, "database"))

        await plugins.PluginManager().load(plugin)

    # Somebody forgot `unload_all`, and asyncio cancels every task.
    await asyncio.to_thread(asyncio.run, main())
    assert notes == ["+database", "CancelledError in database", "-database"]
