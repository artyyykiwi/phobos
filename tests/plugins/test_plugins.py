"""Plugins bring a whole feature, and leave nothing behind."""

import asyncio
from collections.abc import AsyncGenerator, Sequence
import contextlib
import datetime
import gc
import logging
from typing import override
import weakref

import pytest

import fake_discord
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
from phobos import plugins
from phobos import shared
from phobos import tasks
from plugins import plugin_room

SOON = datetime.timedelta(milliseconds=2)
OFF = "This is turned off in this server."


class Topic(models.Model, frozen=True, kw_only=True):
    """What a menu is about."""

    name: str


class Note(components.Form[components.Empty]):
    name = "note"
    title = "A note"
    state_type = components.Empty
    text = components.TextField("Text")

    @override
    async def submit(self, context, state) -> None:
        await context.respond(f"Noted: {self.text}")


class Again(components.Button[components.Empty]):
    name = "again"
    label = "Again"
    state_type = components.Empty

    @override
    async def click(self, context, state) -> None:
        await context.open_form(Note.build(state))


class Dice(commands.Command):
    name = "dice"
    description = "Roll a die"

    @override
    async def run(self, context: interactions.Context) -> None:
        row = layouts.row(Again.build(components.Empty()))
        await context.respond("Six", components=[row])


class Wave(commands.UserCommand):
    name = "Wave"

    @override
    async def run(self, context, person, /) -> None:
        await context.respond(f"Hello, {person.username}")


class Quote(commands.MessageCommand):
    name = "Quote"

    @override
    async def run(self, context, message, /) -> None:
        await context.respond(f"> {message.content}")


class Fun(plugins.Plugin):
    """Everything a plugin can have, as a class."""

    name = "fun"

    def __init__(self, notes: list) -> None:
        # `super().__init__()` is missing, as in many programs.
        self.notes = notes

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        self.notes.append(await scope.enter(opened(self.notes)))

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [Dice(), Wave(), Quote()]

    @override
    def provide_components(self) -> Sequence[components.Component]:
        return [Again(), Note()]

    @listeners.listen(events.MessageCreate)
    async def hear(self, event: events.MessageCreate) -> None:
        self.notes.append(event.content)

    @tasks.every(SOON)
    async def tick(self) -> None:
        self.notes.append("tick")


@contextlib.asynccontextmanager
async def opened(notes: list) -> AsyncGenerator[str]:
    try:
        yield "open"
    finally:
        notes.append("closed")


def fun_with_decorators(notes: list) -> plugins.Plugin:
    """The same plugin without a class."""
    fun = plugins.Plugin("fun")

    @fun.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        notes.append(await scope.enter(opened(notes)))

    @fun.form(
        "note",
        "A note",
        components.Empty,
        fields={"text": components.TextField("Text")},
    )
    async def note(context: interactions.Context, _, text: str) -> None:
        await context.respond(f"Noted: {text}")

    @fun.button("again", "Again", components.Empty)
    async def again(context: interactions.Context, state) -> None:
        await context.open_form(note.build(state))

    @fun.command()
    async def dice(context: interactions.Context) -> None:
        """Roll a die."""
        row = layouts.row(again.build(components.Empty()))
        await context.respond("Six", components=[row])

    @fun.user_command("Wave")
    async def wave(context: interactions.Context, person: models.User) -> None:
        await context.respond(f"Hello, {person.username}")

    @fun.message_command("Quote")
    async def quote(
        context: interactions.Context, message: models.Message
    ) -> None:
        await context.respond(f"> {message.content}")

    @fun.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        notes.append(event.content)

    @fun.every(SOON)
    async def tick() -> None:
        notes.append("tick")

    return fun


STYLES = pytest.mark.parametrize(
    "build", [Fun, fun_with_decorators], ids=["class", "decorators"]
)


@STYLES
async def test_a_plugin_works_as_a_class_and_as_an_object_with_decorators(
    room, build
) -> None:
    await room.plugins.load(build(room.notes))

    assert list(room.plugins.loaded) == ["fun"]
    assert room.notes[0] == "open"

    await room.say("hi")
    assert "hi" in room.notes

    message = await room.use("dice")
    assert message["content"] == "Six"

    ada = room.ada
    await room.do(ada.press("Again", message))
    await room.do(ada.fill(text="Nice"))
    assert room.later() == ["Noted: Nice"]

    await room.do(ada.right_click("Wave", 2, room.person(20).user))
    assert ada.answer["message"]["content"] == "Hello, ada"
    await room.do(ada.right_click("Quote", 3, ada.write("Wow")))
    assert ada.answer["message"]["content"] == "> Wow"

    await fake_discord.until(lambda: room.notes.count("tick") >= 2)


@STYLES
async def test_after_unloading_nothing_is_left(room, build) -> None:
    before = plugin_room.own_tasks()
    await room.plugins.load(build(room.notes))
    message = await room.use("dice")
    await fake_discord.until(lambda: "tick" in room.notes)

    await room.plugins.unload("fun")

    assert room.notes[-1] == "closed"
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []
    assert plugin_room.own_tasks() == before
    room.notes.clear()
    await room.say("hi")
    assert await room.press("Again", message) is None
    assert room.notes == []
    # The registries have forgotten it, so the same names are free.
    await room.plugins.load(build(room.notes))


async def test_jobs_and_files_end_with_the_plugin(room, tmp_path) -> None:
    path = tmp_path / "diary.txt"
    diary = plugins.Plugin("diary")
    opened_files, ended = [], []

    async def write() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            ended.append(opened_files[0].closed)

    @diary.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        opened_files.append(
            await scope.enter(path.open("w", encoding="utf-8"))
        )
        scope.spawn(write())

    before = plugin_room.own_tasks()
    await room.plugins.load(diary)
    await plugin_room.settle()
    await room.plugins.unload("diary")

    assert opened_files[0].closed
    assert ended == [False]  # The job ends first, because it came last.
    assert plugin_room.own_tasks() == before


@STYLES
async def test_nothing_keeps_an_unloaded_plugin_alive(room, build) -> None:
    plugin = build(room.notes)
    gone = weakref.ref(plugin)
    await room.plugins.load(plugin)
    await room.press("Again", await room.use("dice"))
    await room.say("hi")
    await fake_discord.until(lambda: "tick" in room.notes)

    await room.plugins.unload("fun")
    del plugin
    gc.collect()

    assert gone() is None


@STYLES
async def test_an_unloaded_plugin_forgets_its_scope(room, build) -> None:
    # A plugin in a variable of a program lives on, but only the object.
    plugin = build(room.notes)
    found = []

    async def look(scope: plugins.Scope) -> None:
        found.append(weakref.ref(scope))

    plugin.when_loaded(look)
    await room.plugins.load(plugin)
    await room.plugins.unload("fun")
    gc.collect()

    assert found[0]() is None


class Notebook(plugins.FeatureHolder):
    """Keeps everything. A bot could be one, too."""

    def __init__(self) -> None:
        self.parts = []

    @override
    def subscribe(self, event_type, function):
        return self._keep((event_type, function))

    @override
    def add(self, command):
        return self._keep(command)

    @override
    def add_component(self, component):
        return self._keep(component)

    @override
    def add_timer(self, timer):
        return self._keep(timer)

    def _keep(self, part):
        self.parts.append(part)
        return lambda: self.parts.remove(part)


def test_a_holder_of_your_own_gets_every_style() -> None:
    book = Notebook()
    nine = datetime.time(9, tzinfo=datetime.UTC)

    @book.button(
        "go",
        "Go",
        components.Empty,
        style=models.ButtonStyle.DANGER,
        checks=[hooks.guild_only],
    )
    async def go(context: interactions.Context, state) -> None: ...

    @book.form(
        "ask",
        "Ask",
        components.Empty,
        fields={"text": components.TextField("Text")},
        checks=[hooks.guild_only],
    )
    async def ask(context: interactions.Context, state, text: str): ...

    @book.daily(nine)
    @book.every(SOON)
    async def tick() -> None: ...

    @book.command()
    async def ping(context: interactions.Context) -> None:
        """Ping."""

    @book.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None: ...

    every, daily = book.parts[2:4]
    assert book.parts == [
        *(go, ask, every, daily, ping),
        (events.MessageCreate, hear),
    ]
    assert go.build(components.Empty()).style is models.ButtonStyle.DANGER
    assert [*go.checks, *ask.checks] == [hooks.guild_only] * 2
    assert every.schedule.interval == SOON
    assert daily.schedule.time == nine


def test_a_holder_passes_on_every_setting_of_a_component() -> None:
    book = Notebook()
    heart = "\N{BLACK HEART SUIT}"

    @book.button("go", "Go", emoji=heart)
    async def go(context: interactions.Context) -> None: ...

    @book.menu(
        "color",
        "Pick",
        choices=["Red", "Blue"],
        min_values=0,
        max_values=2,
        checks=[hooks.guild_only],
    )
    async def color(
        context: interactions.Context, picked: Sequence[str]
    ) -> None: ...

    @book.menu(
        "where",
        "Where?",
        Topic,
        channel_types=[models.ChannelType.GUILD_TEXT],
        ephemeral=True,
    )
    async def where(
        context: interactions.Context,
        topic: Topic,
        picked: Sequence[models.Channel],
    ) -> None: ...

    @book.form("ask", "Ask", fields={"text": components.TextField("Text")})
    async def ask(context: interactions.Context, text: str) -> None: ...

    assert book.parts == [go, color, where, ask]
    assert go.build().emoji == models.PartialEmoji(name=heart)
    menu = color.build()
    assert isinstance(menu, models.StringSelect)
    assert [option.label for option in menu.options] == ["Red", "Blue"]
    assert (menu.min_values, menu.max_values) == (0, 2)
    assert (menu.placeholder, color.checks) == ("Pick", [hooks.guild_only])
    channels = where.build(Topic(name="news"))
    assert isinstance(channels, models.ChannelSelect)
    assert channels.channel_types == (models.ChannelType.GUILD_TEXT,)
    assert where.ephemeral
    assert ask.build().custom_id == "ask~"


async def test_a_plugin_can_have_a_menu(room) -> None:
    fun = plugins.Plugin("fun")

    @fun.menu("color", choices=["Red", "Blue"])
    async def color(
        context: interactions.Context, picked: Sequence[str]
    ) -> None:
        await context.respond(f"You picked {picked[0]}")

    @fun.command()
    async def paint(context: interactions.Context) -> None:
        """Paint it."""
        row = layouts.row(color.build(only_for=room.ada.id))
        await context.respond("What color?", components=[row])

    await room.plugins.load(fun)
    message = await room.use("paint")
    await room.do(room.ada.pick(message, "Blue"))
    assert room.later() == ["You picked Blue"]

    await room.plugins.unload("fun")
    assert room.leftovers() == []


# All or nothing.


class Halfway(Fun):
    """The third command has a name that is taken."""

    name = "halfway"

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [Dice(), Wave(), Dice()]


class BadLoad(Fun):
    name = "bad-load"

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        await super().on_load(scope)
        scope.subscribe(events.MessageCreate, self.hear)
        scope.spawn(asyncio.Event().wait())
        raise RuntimeError("no database")


class BadTimer(Fun):
    name = "bad-timer"

    @tasks.every(SOON)
    async def later(self, seconds: float) -> None: ...


class BadComponent(Fun):
    name = "bad-component"

    @override
    def provide_components(self) -> Sequence[components.Component]:
        return [Again(), Note(), Again()]


@pytest.mark.parametrize(
    ("build", "text"),
    [
        (BadLoad, "RuntimeError: no database"),
        (Halfway, "/dice is taken by Dice"),
        (BadTimer, "BadTimer.later"),
        (BadComponent, "the name 'again' is taken"),
    ],
)
async def test_a_plugin_that_fails_halfway_leaves_nothing(
    room, build, text
) -> None:
    before = plugin_room.own_tasks()
    gone = None

    with pytest.raises(errors.PluginError, match=text) as caught:
        plugin = build(room.notes)
        gone = weakref.ref(plugin)
        await room.plugins.load(plugin)

    assert f"The plugin {build.name!r} was not loaded" in str(caught.value)
    assert room.notes == ["open", "closed"]
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []
    assert plugin_room.own_tasks() == before
    del plugin, caught
    gc.collect()
    assert gone() is None
    await room.plugins.load(Fun(room.notes))  # Every name is free again.


async def test_a_cancel_in_the_middle_leaves_nothing(room) -> None:
    class Slow(Fun):
        @override
        async def on_load(self, scope: plugins.Scope) -> None:
            await super().on_load(scope)
            scope.subscribe(events.MessageCreate, self.hear)
            await asyncio.Event().wait()

    before = plugin_room.own_tasks()
    loading = asyncio.create_task(room.plugins.load(Slow(room.notes)))
    await fake_discord.until(lambda: room.notes == ["open"])
    loading.cancel()
    await asyncio.wait([loading])

    assert loading.cancelled()
    assert room.notes == ["open", "closed"]
    assert room.leftovers() == []
    assert plugin_room.own_tasks() == before
    await room.plugins.load(Fun(room.notes))


async def test_a_plugin_that_swallows_the_cancel_does_not_load(room) -> None:
    class Stubborn(Fun):
        @override
        async def on_load(self, scope: plugins.Scope) -> None:
            await super().on_load(scope)
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.Event().wait()

    loading = asyncio.create_task(room.plugins.load(Stubborn(room.notes)))
    await fake_discord.until(lambda: room.notes == ["open"])
    loading.cancel()
    async with asyncio.timeout(5):
        await asyncio.wait([loading])

    assert loading.cancelled()
    assert room.notes[-1] == "closed"
    assert room.leftovers() == []


# Off in one server.


class Shop(Fun):
    """Works everywhere except in one server."""

    name = "shop"

    @override
    def provide_components(self) -> Sequence[components.Component]:
        return [*super().provide_components(), Book()]

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [*super().provide_commands(), Read(), Pick()]

    @override
    def is_enabled(self, guild_id: int) -> bool:
        return guild_id != plugin_room.SERVER


class Book(components.Pages):
    name = "book"
    for_everyone = True

    @override
    async def count(self) -> int:
        return 3

    @override
    async def show(self, number: int) -> str:
        return f"Page {number}"


class Read(commands.Command):
    name = "read"
    description = "Read a book"

    @override
    async def run(self, context: interactions.Context) -> None:
        await Book().open(context)


class Pick(commands.Command):
    name = "pick"
    description = "Pick something"
    fruit = commands.string("What", autocomplete=True)

    @override
    async def run(self, context: interactions.Context) -> None: ...

    @override
    async def suggest(self, option: str, text: str) -> list[str]:
        return ["apple"]


async def test_is_enabled_turns_a_plugin_off_in_one_server(room) -> None:
    await room.plugins.load(Shop(room.notes))
    elsewhere = (plugin_room.OTHER_SERVER, None)

    for server in elsewhere:
        await room.say(f"from {server}", server=server)
    await room.say("from the server", server=plugin_room.SERVER)
    heard = [note for note in room.notes if note.startswith("from")]
    assert heard == ["from 21", "from None"]

    for server in elsewhere:
        assert (await room.use("dice", server=server))["content"] == "Six"
    message = await room.use("dice", server=plugin_room.OTHER_SERVER)
    assert (await room.use("dice"))["content"] == OFF

    await room.press("Again", message)
    assert room.later() == [OFF]

    for server in (plugin_room.SERVER, *elsewhere):
        person = room.person(server)
        await room.do(person.type("pick", "fruit", "a"))
        names = [each["name"] for each in person.answer["data"]["choices"]]
        assert names == ([] if server == plugin_room.SERVER else ["apple"])


async def test_pages_cannot_turn_where_the_plugin_is_off(room) -> None:
    await room.plugins.load(Shop(room.notes))
    book = await room.use("read", server=plugin_room.OTHER_SERVER)

    book = await room.press("Next", book, server=plugin_room.OTHER_SERVER)
    assert book["content"] == "Page 1"

    same = await room.press("Next", book, server=plugin_room.SERVER)
    assert same["content"] == "Page 1"
    assert room.later() == [OFF]


async def test_an_object_can_be_off_in_one_server_too(room) -> None:
    shop = plugins.Plugin("shop", is_enabled=lambda server: server == 21)

    @shop.listen(events.MessageCreate)
    async def hear(event: events.MessageCreate) -> None:
        room.notes.append(event.guild_id)

    await room.plugins.load(shop)
    for server in (20, 21, None):
        await room.say("hi", server=server)

    assert room.notes == [21, None]


@pytest.mark.parametrize(
    "answer", [RuntimeError("no config"), "yes", None], ids=repr
)
async def test_a_broken_is_enabled_hides_the_plugin_and_is_logged(
    room, caplog, answer
) -> None:
    class Broken(Shop):
        @override
        def is_enabled(self, guild_id: int) -> bool:
            if isinstance(answer, Exception):
                raise answer
            return answer

    await room.plugins.load(Broken(room.notes))
    await room.say("hi")
    message = await room.use("dice")
    await room.say("directly", server=None)

    assert "hi" not in room.notes
    assert "directly" in room.notes
    assert message["content"] == OFF
    lines = [one for one in caplog.records if "is_enabled" in one.message]
    assert len(lines) == 2
    assert all("'shop'" in one.message for one in lines)
    assert all(one.exc_info for one in lines)


async def test_events_about_the_server_itself_stop_too(room) -> None:
    class Census(plugins.Plugin):
        name = "census"

        @listeners.listen(events.Event)
        async def hear(self, event: events.Event) -> None:
            room.notes.append(type(event).__name__)

        @override
        def is_enabled(self, guild_id: int) -> bool:
            return guild_id != 20

    await room.plugins.load(Census())
    for server in ("20", "21"):
        room.send("GUILD_CREATE", {"id": server, "name": "A"})
        room.send("GUILD_UPDATE", {"id": server, "name": "A"})
        room.send("GUILD_DELETE", {"id": server})
        room.send("GUILD_ROLE_DELETE", {"guild_id": server, "role_id": "1"})
    room.send("RESUMED", {})
    await room.dispatcher.finish()

    assert room.notes == [
        *("GuildCreate", "GuildUpdate", "GuildDelete", "GuildRoleDelete"),
        "Resumed",
    ]


def test_every_event_of_a_server_says_which_one() -> None:
    about_no_server = {
        *("RATE_LIMITED", "READY", "RESUMED", "USER_UPDATE"),
        *(f"SUBSCRIPTION_{end}" for end in ("CREATE", "UPDATE", "DELETE")),
    }
    about_itself = {"GUILD_CREATE", "GUILD_UPDATE", "GUILD_DELETE"}
    for name, kind in events.KINDS.items():
        if name not in about_no_server | about_itself:
            assert "guild_id" in kind.__struct_fields__, name


async def test_a_plugin_that_is_off_opens_no_shared_value(room) -> None:
    @contextlib.asynccontextmanager
    async def transaction():
        room.notes.append("transaction")
        yield 5

    room.dispatcher.shared.put_opener(int, transaction)
    shop = plugins.Plugin("shop", is_enabled=lambda server: server != 20)

    @shop.listen(events.MessageCreate)
    async def hear(
        event: events.MessageCreate, number: shared.Shared[int]
    ) -> None:
        room.notes.append(number)

    await room.plugins.load(shop)
    await room.say("hi", server=20)
    assert room.notes == []
    await room.say("hi", server=21)
    assert room.notes == ["transaction", 5]


# Checks and hooks of a plugin.


def record(notes: list, name: str) -> tuple[hooks.Check, hooks.Hook]:
    async def check(context: interactions.Context) -> None:
        notes.append(f"{name} check")

    @hooks.hook
    async def around(context: interactions.Context) -> AsyncGenerator[None]:
        notes.append(f"{name} starts")
        try:
            yield
        finally:
            notes.append(f"{name} ends")

    return check, around


@pytest.mark.parametrize("style", ["class", "class with super", "object"])
async def test_checks_and_hooks_of_a_plugin_go_around_its_commands(
    room, style
) -> None:
    (check, around), own = (
        record(room.notes, "plugin"),
        record(room.notes, "own"),
    )

    class Guarded(plugins.Plugin):
        name = "guarded"
        checks = (check,)
        hooks = (around,)

        def __init__(self) -> None:
            if style == "class with super":
                super().__init__()

    if style == "object":
        plugin = plugins.Plugin("guarded", checks=[check], hooks=[around])
    else:
        plugin = Guarded()

    @plugin.command(checks=[own[0]], hooks=[own[1]])
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        row = layouts.row(sell.build(components.Empty()))
        await context.respond("Thanks", components=[row])

    @plugin.button("sell", "Sell", components.Empty)
    async def sell(context: interactions.Context, state) -> None:
        room.notes.append("sold")

    await room.plugins.load(plugin)
    message = await room.use("buy")
    assert room.notes == [
        *("plugin starts", "own starts", "plugin check", "own check"),
        *("own ends", "plugin ends"),
    ]
    room.notes.clear()
    await room.press("Sell", message)
    assert room.notes == [
        *("plugin starts", "plugin check", "sold", "plugin ends")
    ]


async def test_a_check_and_a_hook_can_be_methods_of_the_plugin(room) -> None:
    class Counting(plugins.Plugin):
        name = "counting"

        def __init__(self) -> None:
            super().__init__(checks=[self.allow], hooks=[self.count])

        async def allow(self, context: interactions.Context) -> None:
            room.notes.append("check")

        @hooks.hook
        async def count(self, context: interactions.Context):
            room.notes.append("starts")
            yield
            room.notes.append("ends")

        @override
        def provide_commands(self) -> Sequence[commands.AnyCommand]:
            return [Dice()]

    await room.plugins.load(Counting())
    await room.use("dice")
    assert room.notes == ["starts", "check", "ends"]


async def test_checks_that_on_load_sets_count_too(room) -> None:
    class Late(plugins.Plugin):
        name = "late"

        @override
        async def on_load(self, scope: plugins.Scope) -> None:
            self.checks = record(room.notes, "late")[:1]

        @override
        def provide_commands(self) -> Sequence[commands.AnyCommand]:
            return [Dice()]

    await room.plugins.load(Late())
    await room.use("dice")
    assert room.notes == ["late check"]


# More than one plugin.


def named(name: str, *needs: str, notes: list | None = None):
    """Returns a plugin that notes when it opens and closes."""
    plugin = plugins.Plugin(name, needs=needs)

    @contextlib.asynccontextmanager
    async def note() -> AsyncGenerator[None]:
        notes.append(f"+{name}")
        try:
            yield
        finally:
            notes.append(f"-{name}")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        if notes is not None:
            await scope.enter(note())

    return plugin


async def test_needs_blocks_a_wrong_loading_order(room) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(named("reports", "database"))
    assert str(caught.value) == (
        "'reports' needs 'database', but no plugin with this name is loaded. "
        "Load it first."
    )

    await room.plugins.load(named("databases"))
    with pytest.raises(errors.PluginError, match="Did you mean databases"):
        await room.plugins.load(named("reports", "database"))

    await room.plugins.load(named("database"))
    await room.plugins.load(named("reports", "database"))
    assert list(room.plugins.loaded) == ["databases", "database", "reports"]


async def test_needs_blocks_unloading_something_in_use(room) -> None:
    await room.plugins.load(named("database"))
    for name in ("reports", "shop"):
        await room.plugins.load(named(name, "database"))

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.unload("database")
    assert str(caught.value) == (
        "'database' cannot be unloaded, because 'reports' and 'shop' need "
        "it. Unload them first."
    )

    await room.plugins.unload("reports")
    with pytest.raises(errors.PluginError, match="'shop' needs it"):
        await room.plugins.unload("database")
    await room.plugins.unload("shop")
    await room.plugins.unload("database")
    assert dict(room.plugins.loaded) == {}


async def test_the_end_of_the_program_unloads_the_newest_first(room) -> None:
    notes = room.notes

    manager = plugins.PluginManager()

    async def program() -> None:
        async with manager:
            await manager.load(named("database", notes=notes))
            await manager.load(named("reports", "database", notes=notes))
            await manager.load(named("shop", "database", notes=notes))
            await asyncio.Event().wait()

    running = asyncio.create_task(program())
    await fake_discord.until(lambda: len(manager.loaded) == 3)
    running.cancel()
    await asyncio.wait([running])

    assert running.cancelled()
    assert notes[3:] == ["-shop", "-reports", "-database"]


async def test_a_cancel_while_all_unload_still_unloads_all(
    room, caplog
) -> None:
    stuck = plugins.Plugin("stuck")

    @contextlib.asynccontextmanager
    async def never_closes() -> AsyncGenerator[None]:
        yield
        room.notes.append("stuck")
        await asyncio.Event().wait()

    @stuck.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(never_closes())

    manager = plugins.PluginManager()
    await manager.load(named("one", notes=room.notes))
    await manager.load(stuck)
    await manager.load(named("two", notes=room.notes))
    room.notes.clear()
    ending = asyncio.create_task(manager.unload_all())
    await fake_discord.until(lambda: "stuck" in room.notes)
    ending.cancel()
    await asyncio.wait([ending])

    assert ending.cancelled()
    assert room.notes == ["-two", "stuck", "-one"]
    assert dict(manager.loaded) == {}
    assert "never_closes" in caplog.text or "stuck" in caplog.text


async def test_two_calls_at_the_same_moment_wait_for_each_other(room) -> None:
    notes = room.notes
    slow = plugins.Plugin("slow")

    @slow.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        notes.append("start")
        await plugin_room.settle()
        notes.append("end")

    async with asyncio.TaskGroup() as group:
        group.create_task(room.plugins.load(slow))
        group.create_task(room.plugins.load(named("other", notes=notes)))
        group.create_task(room.plugins.unload("slow"))

    assert notes == ["start", "end", "+other"]
    assert list(room.plugins.loaded) == ["other"]


async def test_on_load_cannot_load_other_plugins(room) -> None:
    class Greedy(plugins.Plugin):
        name = "greedy"

        @override
        async def on_load(self, scope: plugins.Scope) -> None:
            await room.plugins.load(named("other"))

    with pytest.raises(errors.PluginError, match="needs"):
        async with asyncio.timeout(5):
            await room.plugins.load(Greedy())
    assert dict(room.plugins.loaded) == {}


async def test_on_load_cannot_unload_everything(room) -> None:
    greedy = plugins.Plugin("greedy")

    @greedy.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await room.plugins.unload_all()

    with pytest.raises(errors.PluginError, match="wait for itself"):
        async with asyncio.timeout(3):
            await room.plugins.load(greedy)


async def test_on_load_cannot_load_others_in_new_tasks_either(room) -> None:
    greedy = plugins.Plugin("greedy")

    @greedy.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await asyncio.gather(
            room.plugins.load(named("one")), room.plugins.load(named("two"))
        )

    with pytest.raises(errors.PluginError, match="wait for itself"):
        async with asyncio.timeout(3):
            await room.plugins.load(greedy)
    assert dict(room.plugins.loaded) == {}


async def test_a_job_can_load_other_plugins(room) -> None:
    # Nobody waits for a job, so it may start while its plugin loads.
    plugin = plugins.Plugin("first")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        scope.spawn(room.plugins.load(named("second")))
        await plugin_room.settle()

    await room.plugins.load(plugin)
    await fake_discord.until(lambda: len(room.plugins.loaded) == 2)
    assert list(room.plugins.loaded) == ["first", "second"]


@pytest.mark.parametrize("way", ["load", "unload"])
async def test_one_cancel_ends_a_program_while_a_plugin_hangs(
    room, way, caplog
) -> None:
    hanging = plugins.Plugin("hanging")

    async def hang() -> None:
        room.notes.append("hangs")
        await asyncio.Event().wait()

    @contextlib.asynccontextmanager
    async def database() -> AsyncGenerator[None]:
        yield
        if way == "unload":
            await hang()

    @hanging.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(database())
        if way == "load":
            await hang()

    # Nobody waits for what still loads, so the patience is no matter.
    patience = 60 if way == "load" else 0.01
    manager = plugins.PluginManager(patience=patience)

    async def use_admin_command() -> None:
        with pytest.raises(errors.PluginError, match="all plugins unload"):
            if way == "load":
                await manager.load(hanging)
            else:
                await manager.unload("hanging")
        room.notes.append("told")

    async def program() -> None:
        async with manager:
            await manager.load(named("other", notes=room.notes))
            if way == "unload":
                await manager.load(hanging)
            using.append(asyncio.create_task(use_admin_command()))
            await asyncio.Event().wait()

    using: list[asyncio.Task[None]] = []
    running = asyncio.create_task(program())
    await fake_discord.until(lambda: "hangs" in room.notes)
    running.cancel()
    async with asyncio.timeout(3):
        await asyncio.wait([running])
        await asyncio.wait(using)
    await using[0]

    assert running.cancelled()
    assert sorted(room.notes) == ["+other", "-other", "hangs", "told"]
    assert dict(manager.loaded) == {}


@pytest.mark.parametrize("way", ["failed load", "unload"])
async def test_what_closes_already_gets_time_at_the_end(
    room, way, caplog
) -> None:
    plugin = plugins.Plugin("bank")
    may_close = asyncio.Event()

    @contextlib.asynccontextmanager
    async def database() -> AsyncGenerator[None]:
        try:
            yield
        finally:
            room.notes.append("closing")
            await may_close.wait()
            room.notes.append("closed")

    @plugin.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(database())
        if way == "failed load":
            raise ZeroDivisionError

    manager = plugins.PluginManager()
    if way == "failed load":
        working = asyncio.create_task(manager.load(plugin))
    else:
        await manager.load(plugin)
        working = asyncio.create_task(manager.unload("bank"))
    await fake_discord.until(lambda: "closing" in room.notes)
    ending = asyncio.create_task(manager.unload_all())
    await plugin_room.settle()
    assert not ending.done()
    may_close.set()
    await ending

    [problem] = await asyncio.gather(working, return_exceptions=True)
    assert room.notes == ["closing", "closed"]
    assert (way == "unload") == (problem is None)
    assert caplog.records == []


async def test_nothing_loads_after_the_end_of_the_program(room) -> None:
    slow = plugins.Plugin("slow")

    @contextlib.asynccontextmanager
    async def closes_slowly() -> AsyncGenerator[None]:
        yield
        room.notes.append("closing")
        await may_close.wait()

    @slow.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await scope.enter(closes_slowly())

    may_close = asyncio.Event()
    manager = plugins.PluginManager()

    async def program() -> None:
        async with manager:
            await manager.load(slow)

    running = asyncio.create_task(program())
    await fake_discord.until(lambda: "closing" in room.notes)
    during = asyncio.create_task(manager.load(named("during")))
    await plugin_room.settle()
    may_close.set()
    await running

    with pytest.raises(errors.PluginError, match="The program ends"):
        await during
    with pytest.raises(errors.PluginError, match="The program ends"):
        await manager.load(named("after"))
    assert dict(manager.loaded) == {}

    async with manager:  # A new start is fine.
        await manager.load(named("again"))


async def test_what_waits_to_load_is_stopped_at_the_end(room) -> None:
    manager = plugins.PluginManager(patience=0.01)
    hanging = plugins.Plugin("hanging")

    @hanging.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        room.notes.append("hangs")
        await asyncio.Event().wait()

    loading = [
        asyncio.create_task(manager.load(hanging)),
        asyncio.create_task(manager.load(named("late"))),
    ]
    await fake_discord.until(lambda: "hangs" in room.notes)
    async with asyncio.timeout(3):
        await manager.unload_all()
        found = await asyncio.gather(*loading, return_exceptions=True)
    assert [type(each) for each in found] == [errors.PluginError] * 2
    assert dict(manager.loaded) == {}


@STYLES
async def test_plugins_work_with_eager_tasks(room, build) -> None:
    # Such a task runs at once, before `create_task` returns.
    asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
    before = plugin_room.own_tasks()
    greedy = plugins.Plugin("greedy")

    @greedy.when_loaded
    async def prepare(scope: plugins.Scope) -> None:
        await room.plugins.load(named("other"))

    async with asyncio.timeout(5):
        await room.plugins.load(build(room.notes))
        assert (await room.use("dice"))["content"] == "Six"
        with pytest.raises(errors.PluginError, match="wait for itself"):
            await room.plugins.load(greedy)
        await room.plugins.unload("fun")

    assert room.notes[-1] == "closed"
    assert room.leftovers() == []
    assert plugin_room.own_tasks() == before


async def test_loading_works_before_and_after_the_bot_connects(room) -> None:
    before, after = Fun([]), Fun([])
    after.name = "later"
    after.provide_commands = after.provide_components = lambda: []
    async with fake_discord.FakeGateway() as discord:
        await room.plugins.load(before)

        async def run() -> None:
            wanted = intents.Intents.GUILD_MESSAGES
            async with gateway.GatewayClient(
                discord.token, intents=wanted, url=discord.url
            ) as client:
                async for event in client:
                    room.dispatcher.dispatch(event)

        running = asyncio.create_task(run())
        await discord.send("MESSAGE_CREATE", room.ada.write("one"))
        await fake_discord.until(lambda: "one" in before.notes)
        await room.plugins.load(after)
        await discord.send("MESSAGE_CREATE", room.ada.write("two"))
        await fake_discord.until(lambda: "two" in after.notes)
        running.cancel()
        await asyncio.wait([running])

    assert "one" not in after.notes
    assert "two" in before.notes


async def test_loading_writes_no_noise_into_the_log(room, caplog) -> None:
    caplog.set_level(logging.WARNING)
    await room.plugins.load(Fun(room.notes))
    await room.plugins.unload("fun")
    assert caplog.records == []
