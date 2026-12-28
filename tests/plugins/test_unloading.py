"""A plugin closes nothing that its own code still works with."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import json
from typing import Annotated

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
from plugins import plugin_room


class Notebook(plugins.Plugin):
    """A database, and functions that work with it after a mistake.

    Each one waits until the test lets it go.
    """

    name = "notebook"

    def __init__(self, notes: list) -> None:
        super().__init__()
        self.notes = notes
        self.may_fail = asyncio.Event()
        self.may_end = asyncio.Event()
        self.is_open = False

    async def on_load(self, scope: plugins.Scope) -> None:
        await scope.enter(self.open_database())

    @contextlib.asynccontextmanager
    async def open_database(self) -> AsyncGenerator[None]:
        self.is_open = True
        yield
        self.is_open = False
        self.notes.append("database closes")

    async def work(self, name: str) -> None:
        """Works with the database from its start to its end."""
        self.notes.append(f"{name} starts")
        try:
            await self.may_end.wait()
        finally:
            assert self.is_open, "The database is closed."
            self.notes.append(f"{name} ends")

    async def fail(self) -> None:
        self.notes.append("work starts")
        try:
            await self.may_fail.wait()
        finally:
            self.notes.append("work ends")
        raise ValueError("no space left")

    async def deal_with(self, context, error: Exception) -> None:
        self.notes.append(type(error).__name__)
        await self.work("error function")
        await context.respond("Noted.")

    def provide_commands(self) -> list[commands.AnyCommand]:
        @commands.command()
        async def save(context: interactions.Context) -> None:
            """Always fails."""
            await self.fail()

        @save.handles_errors
        async def wrong(
            context: interactions.Context, error: Exception
        ) -> None:
            await self.deal_with(context, error)

        @commands.command()
        async def panel(context: interactions.Context) -> None:
            """Sends a button."""
            row = layouts.row(self.button.build(components.Empty()))
            await context.respond("Panel", components=[row])

        find = commands.command("find", "Finds a note")(find_note)

        @find.suggests
        async def name(option: str, text: str) -> list[str]:
            await self.work("suggestions")
            return ["ada"]

        return [save, panel, find]

    def provide_components(self) -> list[components.Component]:
        @components.button("again", "Again", components.Empty)
        async def again(context: interactions.Context, state) -> None:
            await self.fail()

        @again.handles_errors
        async def wrong(
            context: interactions.Context, error: Exception
        ) -> None:
            await self.deal_with(context, error)

        self.button = again
        return [again]


async def find_note(
    context: interactions.Context,
    name: Annotated[str, commands.string("The name", autocomplete=True)],
) -> None: ...


def make_manager(room, **settings) -> plugins.PluginManager:
    return plugins.PluginManager(
        room,
        dispatcher=room.dispatcher,
        commands=room.commands,
        components=room.components,
        **settings,
    )


async def start(room, way: str) -> None:
    """Uses the command, the button or the suggestions."""
    message = await room.use("panel")
    room.send(
        "INTERACTION_CREATE",
        {
            "command": lambda: room.ada.use("save"),
            "button": lambda: room.ada.press("Again", message),
            "suggestions": lambda: room.ada.type("find", "name", "a"),
        }[way](),
    )


@pytest.mark.parametrize("way", ["command", "button"])
async def test_an_error_function_may_finish_before_anything_closes(
    room, way
) -> None:
    plugin = Notebook(room.notes)
    await room.plugins.load(plugin)
    plugin.may_fail.set()
    await start(room, way)
    await fake_discord.until(lambda: "error function starts" in room.notes)

    unloading = asyncio.create_task(room.plugins.unload("notebook"))
    await plugin_room.settle()
    assert "database closes" not in room.notes
    plugin.may_end.set()
    async with asyncio.timeout(2):  # Less than its patience.
        await unloading
    await room.dispatcher.finish()

    assert room.notes == [
        "work starts",
        "work ends",
        "ValueError",
        "error function starts",
        "error function ends",
        "database closes",
    ]
    first = room.ada.answer.get("message") or {"content": "nothing yet"}
    assert "Noted." in [first["content"], *room.later()]


async def test_suggestions_may_finish_before_anything_closes(room) -> None:
    plugin = Notebook(room.notes)
    await room.plugins.load(plugin)
    await start(room, "suggestions")
    await fake_discord.until(lambda: "suggestions starts" in room.notes)

    unloading = asyncio.create_task(room.plugins.unload("notebook"))
    await plugin_room.settle()
    assert "database closes" not in room.notes
    plugin.may_end.set()
    async with asyncio.timeout(2):
        await unloading
    await room.dispatcher.finish()

    assert room.notes[-2:] == ["suggestions ends", "database closes"]
    assert room.ada.answer["data"]["choices"] == [
        {"name": "ada", "value": "ada"}
    ]


async def test_the_error_function_of_a_stopped_command_gets_time_too(
    room, caplog
) -> None:
    plugin = Notebook(room.notes)
    manager = make_manager(room, patience=0.3)
    await manager.load(plugin)
    await start(room, "command")
    await fake_discord.until(lambda: "work starts" in room.notes)

    unloading = asyncio.create_task(manager.unload("notebook"))
    await fake_discord.until(lambda: "error function starts" in room.notes)
    await plugin_room.settle()
    plugin.may_end.set()
    await unloading

    assert room.notes == [
        "work starts",
        "work ends",
        "TimeoutError",
        "error function starts",
        "error function ends",
        "database closes",
    ]
    # Nothing waits any longer for the person either.
    assert room.ada.answer["message"]["content"] == "Noted."
    assert caplog.text.count("It was stopped") == 1
    assert "cut off" not in caplog.text


async def test_the_error_function_waits_for_the_hooks_of_the_bot(
    room,
) -> None:
    # Between the command and its error function, other code can run.
    @hooks.hook
    async def slow(context: interactions.Context) -> AsyncGenerator[None]:
        try:
            yield
        finally:
            room.notes.append("hook")
            await may_go_on.wait()

    may_go_on = asyncio.Event()
    registry = commands.CommandRegistry(room.rest, hooks=[slow])
    manager = plugins.PluginManager(
        commands=registry, components=room.components
    )
    plugin = Notebook(room.notes)
    plugin.may_fail.set()
    plugin.may_end.set()
    await manager.load(plugin)
    await room.rest.set_commands(9, registry.payload())
    raw = json.dumps(room.ada.use("save")).encode()
    event = events.decode("INTERACTION_CREATE", raw)
    using = asyncio.create_task(registry.handle(event))
    await fake_discord.until(lambda: "hook" in room.notes)

    unloading = asyncio.create_task(manager.unload("notebook"))
    await plugin_room.settle()
    may_go_on.set()
    await asyncio.gather(using, unloading)

    assert room.notes[-2:] == ["error function ends", "database closes"]


async def test_who_still_waits_in_a_hook_of_the_bot_holds_up_nothing(
    room,
) -> None:
    @hooks.hook
    async def slow(context: interactions.Context) -> AsyncGenerator[None]:
        room.notes.append("hook")
        if len(room.notes) == 1:  # Only the first person has to wait.
            await may_go_on.wait()
        yield

    may_go_on = asyncio.Event()
    registry = commands.CommandRegistry(room.rest, hooks=[slow])
    manager = plugins.PluginManager(
        commands=registry, components=room.components
    )
    plugin = Notebook(room.notes)
    await manager.load(plugin)
    await room.rest.set_commands(9, registry.payload())
    people = []
    for notes in (1, 3):
        raw = json.dumps(room.ada.use("save")).encode()
        event = events.decode("INTERACTION_CREATE", raw)
        people.append(asyncio.create_task(registry.handle(event)))
        await fake_discord.until(lambda count=notes: len(room.notes) == count)

    plugin.may_fail.set()
    plugin.may_end.set()
    async with asyncio.timeout(2):  # Less than its patience.
        await manager.unload("notebook")

    assert [person.done() for person in people] == [False, True]
    may_go_on.set()
    await asyncio.gather(*people)


@pytest.mark.parametrize("way", ["error function", "suggestions"])
async def test_nothing_that_hangs_outlives_the_plugin(
    room, way, caplog
) -> None:
    plugin = Notebook(room.notes)
    plugin.may_fail.set()
    before = plugin_room.own_tasks()
    manager = make_manager(room, patience=0.05)
    await manager.load(plugin)
    await start(room, "command" if way == "error function" else way)
    await fake_discord.until(lambda: f"{way} starts" in room.notes)

    async with asyncio.timeout(3):
        await manager.unload("notebook")
        await room.dispatcher.finish()

    assert room.notes[-2:] == [f"{way} ends", "database closes"]
    assert plugin_room.own_tasks() == before
    assert "still runs" not in caplog.text
    if way == "suggestions":
        assert room.ada.answer["data"]["choices"] == []
        assert "It was stopped" in caplog.text
    else:
        assert "needed too long" in caplog.text
        # The error of the command itself has reached its function, so
        # the end of that one is no crash.
        assert "Traceback" not in caplog.text


async def test_somebody_in_a_hurry_waits_for_no_error_function(room) -> None:
    plugin = Notebook(room.notes)
    manager = make_manager(room, patience=0.2)
    await manager.load(plugin)
    await start(room, "command")
    await fake_discord.until(lambda: "work starts" in room.notes)
    unloading = asyncio.create_task(manager.unload("notebook"))
    await plugin_room.settle()

    unloading.cancel()
    async with asyncio.timeout(3):
        await asyncio.wait([unloading])
        await room.dispatcher.finish()

    assert unloading.cancelled()
    assert room.notes[-3:] == [
        "error function starts",
        "error function ends",
        "database closes",
    ]


async def test_an_error_function_can_unload_its_own_plugin(room) -> None:
    plugin = plugins.Plugin("admin")

    @plugin.command()
    async def off(context: interactions.Context) -> None:
        """Turn this off."""
        raise ValueError("a bad moment")

    @off.handles_errors
    async def wrong(context: interactions.Context, error: Exception) -> None:
        async with asyncio.timeout(2):  # Less than its own patience.
            await room.plugins.unload("admin")
        await context.respond("Goodbye")

    await room.plugins.load(plugin)

    assert (await room.use("off"))["content"] == "Goodbye"
    assert room.leftovers() == []


COUNTER = """
    from phobos import interactions
    from phobos import plugins


    class Counter(plugins.Plugin):
        name = "counter"
        failures = 0

        def save(self):
            return self.failures

        def restore(self, state):
            self.failures = state


    def create(room):
        plugin = Counter()

        @plugin.command()
        async def save(context: interactions.Context) -> None:
            '''Always fails.'''
            raise ValueError("no space left")

        @save.handles_errors
        async def wrong(
            context: interactions.Context, error: Exception
        ) -> None:
            room.notes.append("wrong")
            await room.may_end.wait()
            plugin.failures += 1
            await context.respond("Noted.")

        return plugin
"""


async def test_a_reload_keeps_what_an_error_function_changes(
    room, folder
) -> None:
    room.may_end = asyncio.Event()
    folder.write("plugins.counter", COUNTER)
    await room.plugins.load_file("my_bot.plugins.counter")
    using = asyncio.create_task(room.use("save"))
    await fake_discord.until(lambda: "wrong" in room.notes)

    reloading = asyncio.create_task(room.plugins.reload("counter"))
    await plugin_room.settle()
    room.may_end.set()
    new = await reloading

    assert (await using)["content"] == "Noted."
    assert new.failures == 1


def test_a_manager_works_in_one_event_loop_after_the_other(caplog) -> None:
    # A script without a loop of its own calls `asyncio.run` for each
    # job, and tests often have a new loop for each one.
    dispatcher = listeners.Dispatcher()
    manager = plugins.PluginManager(dispatcher=dispatcher)
    notes: list[str] = []

    async def job() -> None:
        plugin = Notebook(notes)

        async def hear(event: events.GuildDelete) -> None:
            await plugin.work("handler")

        plugin.subscribe(events.GuildDelete, hear)
        plugin.provide_commands = plugin.provide_components = tuple
        async with manager:
            # The second one has to wait for the first one.
            await asyncio.gather(
                manager.load(plugin), manager.load(plugins.Plugin("other"))
            )
            dispatcher.dispatch(events.GuildDelete(id=1))
            await fake_discord.until(lambda: notes)
            loop = asyncio.get_running_loop()
            loop.call_later(0.05, plugin.may_end.set)
        await dispatcher.finish()

    for _ in range(3):
        notes.clear()
        asyncio.run(job())

        assert notes == ["handler starts", "handler ends", "database closes"]
    assert caplog.records == []


async def test_the_manager_knows_the_task_in_which_a_plugin_lives(
    room,
) -> None:
    answers: list[bool] = []

    class Home(plugins.Plugin):
        name = "home"

        async def on_load(self, scope: plugins.Scope) -> None:
            self.task = asyncio.current_task()
            answers.append(room.plugins.owns_task(self.task))
            await scope.enter(self.close_late())

        @contextlib.asynccontextmanager
        async def close_late(self) -> AsyncGenerator[None]:
            yield
            answers.append(room.plugins.owns_task(self.task))

    home = Home()
    await room.plugins.load(home)
    assert room.plugins.owns_task(home.task)
    assert not room.plugins.owns_task(asyncio.current_task())
    await room.plugins.unload("home")
    # Also while it loads, and while it closes everything.
    assert answers == [True, True]
    assert not room.plugins.owns_task(home.task)


async def test_a_cancel_in_line_still_unloads_everything(room) -> None:
    notes: list[str] = []

    class Slow(plugins.Plugin):
        name = "slow"

        async def on_load(self, scope: plugins.Scope) -> None:
            notes.append("slow loads")
            try:
                await asyncio.Event().wait()
            finally:
                notes.append("slow cleans up")
                await asyncio.sleep(0.05)

    await room.plugins.load(Notebook(notes))
    loading = asyncio.create_task(room.plugins.load(Slow()))
    await fake_discord.until(lambda: notes == ["slow loads"])

    ending = asyncio.create_task(room.plugins.unload_all())
    await fake_discord.until(lambda: "slow cleans up" in notes)
    ending.cancel()  # It is not its turn yet.
    await asyncio.wait([ending], timeout=5)
    assert ending.cancelled()
    assert not room.plugins.loaded
    assert notes[2:] == ["database closes"]
    with pytest.raises(errors.PluginError, match="all plugins unload now"):
        await loading


async def test_a_cancel_in_line_does_not_wait_for_what_hangs() -> None:
    manager = plugins.PluginManager(patience=60)
    notes: list[str] = []

    class Closing(plugins.Plugin):
        def __init__(self, name: str, wait: asyncio.Event) -> None:
            super().__init__(name)
            self.wait = wait

        async def on_load(self, scope: plugins.Scope) -> None:
            await scope.enter(self.close())

        @contextlib.asynccontextmanager
        async def close(self) -> AsyncGenerator[None]:
            yield
            notes.append(f"{self.name} closes")
            await self.wait.wait()

    ready = asyncio.Event()
    ready.set()
    await manager.load(Closing("fine", ready))
    await manager.load(Closing("stuck", asyncio.Event()))
    unloading = asyncio.create_task(manager.unload("stuck"))
    await fake_discord.until(lambda: notes == ["stuck closes"])

    ending = asyncio.create_task(manager.unload_all())
    for _ in range(5):
        await asyncio.sleep(0)
    ending.cancel()
    await asyncio.wait([ending], timeout=5)
    assert ending.cancelled()
    assert notes == ["stuck closes", "fine closes"]
    assert not manager.loaded
    with pytest.raises(errors.PluginError, match="all plugins unload now"):
        await unloading
