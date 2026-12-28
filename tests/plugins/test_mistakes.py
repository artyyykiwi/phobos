"""A mistake in a plugin is loud, before the bot connects."""

import asyncio
import datetime
from typing import override

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import listeners
from phobos import permissions
from phobos import plugins
from phobos import tasks


class Base(plugins.Plugin):
    name = "some"


class NoName(plugins.Plugin): ...


class EmptyName(plugins.Plugin):
    name = ""


class Typo(Base):
    def is_enable(self, guild_id: int) -> bool: ...


class NeedTypo(Base):
    need = ("database",)


class ChecksTypo(Base):
    check = (hooks.Cooldown(1, seconds=1),)


class OnLoadTypo(Base):
    async def onload(self, scope) -> None: ...


class ProvideTypo(Base):
    def provide_command(self) -> list: ...


class OneNeed(Base):
    needs = "database"


class OneCheck(Base):
    checks = hooks.Cooldown(1, seconds=1)


class HookInChecks(Base):
    checks = (hooks.Limit(1),)


class PlainLoad(Base):
    def on_load(self, scope) -> None: ...


class AsyncEnabled(Base):
    async def is_enabled(self, guild_id: int) -> bool: ...


class BoolEnabled(Base):
    is_enabled = True


class BadHandlers(Base):
    def provide_handlers(self) -> list:
        raise ZeroDivisionError("oh")


class OwnEnabled(Base):
    def is_enabled(self, guild_id: int) -> bool: ...


class AsyncSave(Base):
    async def save(self) -> object: ...


class OnlySaves(Base):
    def save(self) -> object: ...


class OnlyRestores(Base):
    def restore(self, state) -> None: ...


class AsyncCommands(Base):
    async def provide_commands(self) -> list: ...


class LonelyLoad(Base):
    async def on_load(self) -> None: ...


class GreedyLoad(Base):
    async def on_load(self, scope, database) -> None: ...


class LonelyEnabled(Base):
    def is_enabled(self) -> bool: ...


class GreedySave(Base):
    def save(self, state) -> object: ...

    def restore(self, state) -> None: ...


class LonelyRestore(Base):
    def save(self) -> object: ...

    def restore(self) -> None: ...


class GreedyCommands(Base):
    def provide_commands(self, app) -> list: ...


class GreedyTimer(Base):
    @tasks.every(datetime.timedelta(hours=1))
    async def remind(self, person) -> None: ...


class Unmarked(Base):
    async def on_message_create(self, event) -> None: ...


class Named(Base, listeners.NamedListener):
    async def on_message_create(self, event) -> None: ...


class Ephemeral(Base):
    ephemeral = True


class OnlyInServers(Base):
    guild_only = True


class ForAdults(Base):
    nsfw = True


class ForModerators(Base):
    needs = permissions.Permissions.BAN_MEMBERS


class OneCommand(Base):
    def provide_commands(self) -> commands.Command:
        return Ping()


class NoCommands(Base):
    def provide_commands(self) -> None: ...


class CommandClass(Base):
    def provide_commands(self) -> list:
        return [Ping]


class OneComponent(Base):
    def provide_components(self) -> components.Component:
        return Again()


class Ping(commands.Command):
    name = "ping"
    description = "Ping"

    @override
    async def run(self, context: interactions.Context) -> None: ...


class Again(components.Button[components.Empty]):
    name = "again"
    label = "Again"
    state_type = components.Empty

    @override
    async def click(self, context, state) -> None: ...


HOUR = datetime.timedelta(hours=1)

MISTAKES = [
    (NoName, "NoName: it has no name. Write one into the class"),
    (EmptyName, "EmptyName: it has no name"),
    (Typo, "'is_enable'. Did you mean is_enabled?"),
    (NeedTypo, "'need'. Did you mean needs?"),
    (ChecksTypo, "'check'. Did you mean checks?"),
    (OnLoadTypo, "'onload'. Did you mean on_load?"),
    (ProvideTypo, "'provide_command'. Did you mean provide_commands?"),
    (OneNeed, "OneNeed: needs must be a list"),
    (OneCheck, "OneCheck: checks must be a list"),
    (HookInChecks, "HookInChecks: Limit cannot be a check"),
    (PlainLoad, "PlainLoad.on_load: write it with async def"),
    (AsyncEnabled, "AsyncEnabled.is_enabled: it has async or yield, but"),
    (BoolEnabled, "BoolEnabled.is_enabled: it must be a function, but it"),
    (BadHandlers, "BadHandlers.provide_handlers: ZeroDivisionError: oh."),
    (AsyncSave, "AsyncSave.save: write it without async"),
    (OnlySaves, "OnlySaves: it has only one of save and restore"),
    (OnlyRestores, "OnlyRestores: it has only one of save and restore"),
    (AsyncCommands, "AsyncCommands.provide_commands: write it without async"),
    (LonelyLoad, "LonelyLoad.on_load: it takes too few values"),
    (GreedyLoad, "GreedyLoad.on_load: it asks for 'database'"),
    (GreedyLoad, f"It is in {__file__}, line "),
    (LonelyEnabled, "LonelyEnabled.is_enabled: it takes too few values"),
    (GreedySave, "GreedySave.save: it asks for 'state'"),
    (LonelyRestore, "LonelyRestore.restore: it takes too few values"),
    (GreedyCommands, "GreedyCommands.provide_commands: it asks for 'app'"),
    (GreedyTimer, "GreedyTimer.remind cannot be a timer, because it asks"),
    (GreedyTimer, f"It is in {__file__}, line "),
    (
        Unmarked,
        "Unmarked.on_message_create: nobody calls it. Write "
        "@listeners.listen(events.MessageCreate) above it.",
    ),
    (Named, "Named: a plugin cannot be a NamedListener itself"),
    (Ephemeral, "Ephemeral: a plugin has no ephemeral"),
    (OnlyInServers, "OnlyInServers: a plugin has no guild_only"),
    (ForAdults, "ForAdults: a plugin has no nsfw"),
    (ForModerators, "write checks=[hooks.Needs(...)], or needs= in each"),
    (OneCommand, "OneCommand: provide_commands() must be a list"),
    (NoCommands, "NoCommands: provide_commands() must be a list"),
    (CommandClass, "Ping"),
    (OneComponent, "OneComponent: provide_components() must be a list"),
]


@pytest.mark.parametrize(
    ("build", "text"), MISTAKES, ids=[one.__name__ for one, _ in MISTAKES]
)
async def test_a_mistake_in_a_plugin_is_explained(room, build, text) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(build())
    assert text in str(caught.value)
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []


async def rule(guild_id: int) -> bool: ...


class SlowRule:
    async def __call__(self, guild_id: int) -> bool: ...


def lonely_rule() -> bool: ...


@pytest.mark.parametrize(
    ("build", "text"),
    [
        (
            lambda: plugins.Plugin("shop", needs="bank"),
            "Plugin('shop'): needs must be a list. Put [ ] around it.",
        ),
        (
            lambda: plugins.Plugin("shop", needs=[Base]),
            "Plugin('shop'): needs takes the names of plugins, but there is "
            f"{Base!r} in it.",
        ),
        (
            lambda: plugins.Plugin("shop", hooks=hooks.Limit(1)),
            "Plugin('shop'): hooks must be a list. Put [ ] around it.",
        ),
        (
            lambda: plugins.Plugin("shop", is_enabled=rule),
            "Plugin('shop').is_enabled: it has async or yield, but Phobos "
            "needs its answer at once. Write it without them. It is in "
            f"{__file__}, line {rule.__code__.co_firstlineno}.",
        ),
        (
            lambda: plugins.Plugin("shop", is_enabled=SlowRule()),
            "Plugin('shop').is_enabled: it has async or yield, but Phobos "
            "needs its answer at once. Write it without them. It is in "
            f"{__file__}, line {SlowRule.__call__.__code__.co_firstlineno}.",
        ),
        (
            lambda: plugins.Plugin("shop", is_enabled=lonely_rule),
            "Plugin('shop').is_enabled: it takes too few values. Phobos "
            "passes in guild_id, so add a parameter. It is in "
            f"{__file__}, line {lonely_rule.__code__.co_firstlineno}.",
        ),
        (
            lambda: OwnEnabled(is_enabled=bool),
            "OwnEnabled: it has two is_enabled, a method and an argument. "
            "Remove one of them.",
        ),
    ],
    ids=[
        "one need",
        "class",
        "one hook",
        "async rule",
        "async object",
        "lonely rule",
        "two rules",
    ],
)
async def test_a_mistake_names_the_plugin(room, build, text) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(build())
    assert str(caught.value) == text


@pytest.mark.parametrize("wrong", [Base, None, Ping()], ids=repr)
async def test_only_an_object_can_load(room, wrong) -> None:
    with pytest.raises(errors.PluginError, match="Load an object, such as"):
        await room.plugins.load(wrong)


def test_the_decorators_refuse_mistakes_at_once() -> None:
    plugin = plugins.Plugin("some")

    def plain(*_: object) -> None: ...

    with pytest.raises(errors.PluginError, match="plain: write it with async"):
        plugin.when_loaded(plain)

    async def lonely() -> None: ...

    async def greedy(scope, database) -> None: ...

    for wrong in (lonely, greedy):
        with pytest.raises(errors.PluginError, match=f"{wrong.__name__}: it "):
            plugin.when_loaded(wrong)
        with pytest.raises(errors.PluginError, match=r"It is in .*\.py, line"):
            plugin.when_loaded(wrong)
    with pytest.raises(ValueError, match="plain cannot be a timer"):
        plugin.every(HOUR)(plain)
    with pytest.raises(errors.SignatureError, match="plain: write it"):
        plugin.listen(events.MessageCreate)(plain)


async def test_two_plugins_with_one_name_are_refused(room) -> None:
    first, second = plugins.Plugin("dice"), Base()
    second.name = "dice"
    await room.plugins.load(first)

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(second)
    assert str(caught.value) == (
        "Two plugins have the name 'dice': Plugin and Base. Rename one of "
        "them."
    )
    with pytest.raises(errors.PluginError, match="'dice' is loaded already"):
        await room.plugins.load(first)
    assert dict(room.plugins.loaded) == {"dice": first}


async def test_one_object_cannot_be_in_two_managers(room) -> None:
    plugin = plugins.Plugin("dice")
    await room.plugins.load(plugin)
    other = plugins.PluginManager()
    with pytest.raises(errors.PluginError, match="Make a new one"):
        await other.load(plugin)

    await room.plugins.unload("dice")
    await other.load(plugin)
    await other.unload_all()


async def test_a_loaded_plugin_takes_nothing_new(room) -> None:
    plugin = plugins.Plugin("dice")
    await room.plugins.load(plugin)

    with pytest.raises(errors.PluginError, match=r"such as scope.add\(...\)"):
        plugin.add(Ping())
    with pytest.raises(errors.PluginError, match="takes nothing new"):

        @plugin.when_loaded
        async def prepare(scope: plugins.Scope) -> None: ...

    await room.plugins.unload("dice")
    plugin.add(Ping())
    await room.plugins.load(plugin)
    assert room.leftovers() == ["ping"]


async def test_what_a_plugin_collects_can_be_removed(room) -> None:
    plugin = plugins.Plugin("dice")
    remove_ping = plugin.add(Ping())
    remove_again = plugin.add_component(Again())
    remove_again()
    remove_again()
    await room.plugins.load(plugin)
    room.components.add(Again())  # The name is free.
    assert room.leftovers() == ["ping"]

    remove_ping()  # This works while it is loaded, too.
    assert room.leftovers() == []
    await room.plugins.unload("dice")
    await room.plugins.load(plugin)
    assert room.leftovers() == []


@pytest.mark.parametrize(
    ("add", "text"),
    [
        (lambda one: one.add(Ping()), r"It has a command.*commands=\.\.\."),
        (
            lambda one: one.add_component(Again()),
            r"It has a button.*components=\.\.\.",
        ),
        (
            lambda one: one.subscribe(events.MessageCreate, hear),
            r"It hears events.*dispatcher=\.\.\.",
        ),
    ],
    ids=["commands", "components", "events"],
)
async def test_a_manager_without_a_registry_says_so(add, text) -> None:
    plugin = plugins.Plugin("some")
    add(plugin)
    with pytest.raises(errors.PluginError, match=text):
        await plugins.PluginManager().load(plugin)


async def hear(event: events.MessageCreate) -> None: ...


async def test_a_plugin_needs_only_what_it_uses() -> None:
    async with plugins.PluginManager() as manager:
        await manager.load(plugins.Plugin("some"))


async def test_the_constructor_does_not_hide_what_the_class_says() -> None:
    class Shop(plugins.Plugin):
        name = "shop"
        needs = ("bank",)
        checks = (hooks.Cooldown(1, seconds=1),)
        hooks = (hooks.Limit(1),)

    for shop in (Shop(), Shop("other")):
        assert (shop.needs, shop.checks, shop.hooks) == (
            Shop.needs,
            Shop.checks,
            Shop.hooks,
        )
    assert Shop("other").name == "other"
    assert Shop(needs=[]).needs == []


async def test_a_plugin_that_is_not_loaded_cannot_unload(room) -> None:
    await room.plugins.load(plugins.Plugin("dice"))
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.unload("dise")
    assert str(caught.value) == (
        "No plugin with the name 'dise' is loaded. Did you mean dice?"
    )


async def test_methods_and_lists_with_ordinary_names_are_fine(room) -> None:
    class Fine(Base):
        books = ("a", "b")
        saves = 5

        def check(self) -> None: ...
        def store(self) -> None: ...
        def find_commands(self) -> None: ...
        async def answer_message(self) -> None: ...

        @listeners.listen(events.MessageCreate)
        async def on_message_create(self, event) -> None: ...

        async def load(self) -> None: ...

    await room.plugins.load(Fine())


def test_a_plugin_whose_loop_has_ended_is_a_loud_mistake() -> None:
    manager = plugins.PluginManager()

    async def enter() -> None:
        async with manager:
            pass

    asyncio.run(manager.load(plugins.Plugin("lost")))

    with pytest.raises(errors.PluginError, match="'lost' has ended together"):
        asyncio.run(enter())
