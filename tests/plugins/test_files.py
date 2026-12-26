"""Plugins come from files and from whole folders."""

import asyncio
import gc
import importlib
import os
import py_compile
import sys
import typing
import weakref

import pytest

from phobos import errors
from phobos import plugins

DICE = """
    from phobos import plugins

    plugin = plugins.Plugin("dice")

    @plugin.command()
    async def dice(context):
        '''Roll a die.'''
        await context.respond("Six")
"""


def file(name: str, *needs: str, code: str = "") -> str:
    """Returns the text of a file that notes when it loads."""
    return f"""
        import contextlib

        from phobos import plugins

        {code}

        def create(room):
            plugin = plugins.Plugin({name!r}, needs={needs!r})

            @plugin.when_loaded
            async def prepare(scope):
                room.notes.append({name!r})
                await scope.enter(closing(room, {name!r}))

            return plugin

        @contextlib.contextmanager
        def closing(room, name):
            yield
            room.notes.append("-" + name)
    """


async def test_a_file_has_a_variable_or_a_function(room, folder) -> None:
    folder.write("plugins.dice", DICE)
    folder.write("plugins.music", file("music"))

    dice = await room.plugins.load_file("my_bot.plugins.dice")
    music = await room.plugins.load_file("my_bot.plugins.music")

    assert dict(room.plugins.loaded) == {"dice": dice, "music": music}
    assert room.notes == ["music"]
    assert (await room.use("dice"))["content"] == "Six"


async def test_a_command_with_the_name_create_is_no_function(
    room, folder
) -> None:
    text = DICE.replace("def dice(", "def create(")
    folder.write("plugins.dice", text)
    await room.plugins.load_file("my_bot.plugins.dice")
    assert (await room.use("create"))["content"] == "Six"


async def test_a_file_can_use_both_for_one_plugin(room, folder) -> None:
    folder.write(
        "plugins.one",
        DICE
        + """
    async def create(context): ...  # This is no function for Phobos.
""",
    )
    await room.plugins.load_file("my_bot.plugins.one")
    await room.plugins.unload("dice")

    more = """
    def create(room):
        room.notes.append("created")
        return plugin
"""
    folder.write("plugins.dice", DICE + more)
    await room.plugins.load_file("my_bot.plugins.dice")
    assert room.notes == ["created"]

    folder.write(
        "plugins.two",
        DICE + more.replace("return plugin", "return plugins.Plugin('b')"),
    )
    with pytest.raises(errors.PluginError, match="two plugins, one in"):
        await room.plugins.load_file("my_bot.plugins.two")


MISTAKES = {
    "nothing": ("x = 1", "There is no plugin in this file"),
    "class": (
        "from phobos import plugins\nplugin = plugins.Plugin",
        "There is no plugin in this file",
    ),
    "async": (
        "async def create(room): ...",
        "Write create without async",
    ),
    "no return": ("def create(room): ...", "create returned NoneType"),
    "arguments": ("def create(): ...", "TypeError: create"),
    "syntax": ("def create(room:", "SyntaxError: "),
    "raise": ("1 / 0", "ZeroDivisionError: division by zero."),
    "exit": ("import sys\nsys.exit('bye')", "SystemExit: bye."),
    "import": ("import nothing_here", "No module named 'nothing_here'"),
    "neighbour": ("import my_bot.nothing", "No module named 'my_bot.noth"),
    "no name": (
        "from phobos import plugins\nplugin = plugins.Plugin()",
        "it has no name",
    ),
}


@pytest.mark.parametrize("case", MISTAKES)
async def test_a_broken_file_says_what_is_wrong(room, folder, case) -> None:
    text, message = MISTAKES[case]
    folder.write("plugins.bad", "")
    (folder.root / "plugins" / "bad.py").write_text(text, encoding="utf-8")

    with pytest.raises(errors.PluginError, match=message) as caught:
        await room.plugins.load_file("my_bot.plugins.bad")

    assert "my_bot.plugins.bad" in str(caught.value)
    assert dict(room.plugins.loaded) == {}
    assert "my_bot.plugins.bad" not in folder.modules()
    # The next try reads the file again.
    folder.write("plugins.bad", DICE)
    await room.plugins.load_file("my_bot.plugins.bad")


@pytest.mark.parametrize(
    "name",
    ["my_bot.plugins.dise", "no_bot.dice", ".dice", "", "my_bot/plugins/dice"],
)
async def test_a_wrong_name_of_a_file_is_explained(room, folder, name) -> None:
    folder.write("plugins.dice", DICE)
    with pytest.raises(errors.PluginError, match="There is no such file"):
        await room.plugins.load_file(name)
    with pytest.raises(errors.PluginError, match="There is no such file"):
        await room.plugins.load_folder(name)


async def test_a_file_that_does_not_load_is_forgotten(room, folder) -> None:
    folder.write("plugins.dice", DICE)
    folder.write("plugins.also", DICE)
    await room.plugins.load_file("my_bot.plugins.dice")

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load_file("my_bot.plugins.also")
    assert str(caught.value) == (
        "Two plugins have the name 'dice': my_bot.plugins.dice and "
        "my_bot.plugins.also. Rename one of them."
    )
    assert "my_bot.plugins.also" not in folder.modules()
    assert not hasattr(folder.modules()["my_bot.plugins"], "also")

    with pytest.raises(errors.PluginError, match="is loaded already"):
        await room.plugins.load_file("my_bot.plugins.dice")
    assert "my_bot.plugins.dice" in folder.modules()


async def test_a_cancelled_file_is_forgotten(room, folder) -> None:
    text = file("slow")
    text = text.replace("room.notes", "await room.wait(); room.notes", 1)
    folder.write("plugins.slow", text)
    started = asyncio.Event()

    async def wait() -> None:
        started.set()
        await asyncio.Event().wait()

    room.wait = wait
    loading = asyncio.create_task(
        room.plugins.load_file("my_bot.plugins.slow")
    )
    await started.wait()
    loading.cancel()
    await asyncio.wait([loading])

    assert loading.cancelled()
    assert "my_bot.plugins.slow" not in folder.modules()


async def test_a_file_that_was_just_written_is_found(room, folder) -> None:
    folder.write("plugins.music", file("music"))
    await room.plugins.load_file("my_bot.plugins.music")
    inside = folder.root / "plugins"
    before = inside.stat()
    folder.write("plugins.dice", DICE)
    # Python looks at the time of the folder, and this can be too coarse.
    os.utime(inside, ns=(before.st_atime_ns, before.st_mtime_ns))
    await room.plugins.load_file("my_bot.plugins.dice")


async def test_nothing_keeps_an_unloaded_file_alive(room, folder) -> None:
    folder.write("plugins.dice", DICE)
    plugin = weakref.ref(await room.plugins.load_file("my_bot.plugins.dice"))
    module = weakref.ref(folder.modules()["my_bot.plugins.dice"])
    await room.use("dice")

    await room.plugins.unload("dice")
    gc.collect()

    assert plugin() is None
    assert module() is None
    assert not hasattr(folder.modules()["my_bot.plugins"], "dice")


async def test_generic_classes_live_until_python_forgets_them(
    room, folder
) -> None:
    # `typing` itself remembers the last 128 of `Button[Target]`. That
    # is why a file with one can stay for a while. It is no leak.
    folder.write(
        "plugins.dice",
        """
        from phobos import components
        from phobos import models
        from phobos import plugins

        class Target(models.Model):
            count: int

        class Again(components.Button[Target]):
            name = "again"
            label = "Again"
            state_type = Target

            async def click(self, context, state): ...

        plugin = plugins.Plugin("dice")
        plugin.add_component(Again())
        """,
    )
    plugin = weakref.ref(await room.plugins.load_file("my_bot.plugins.dice"))
    await room.plugins.unload("dice")
    for clean in typing._cleanups:
        clean()
    gc.collect()
    assert plugin() is None


async def test_a_fix_in_a_helper_is_read_after_a_failure(room, folder) -> None:
    folder.write("tools", "WORD = 'stays'")
    folder.write("plugins._data", "POOL = 1")
    folder.write(
        "plugins.dice",
        """
        from my_bot import tools
        from my_bot.plugins import _data
        from phobos import plugins

        def create(room):
            plugin = plugins.Plugin("dice")

            @plugin.when_loaded
            async def prepare(scope):
                room.notes.append(tools.WORD + _data.SIZE)

            return plugin
        """,
    )
    tools = importlib.import_module("my_bot.tools")
    before = folder.modules()

    with pytest.raises(errors.PluginError, match="no attribute 'SIZE'"):
        await room.plugins.load_file("my_bot.plugins.dice")
    # Only what this attempt has brought goes away.
    assert folder.modules() == before

    folder.write("plugins._data", "SIZE = '!'")
    await room.plugins.load_file("my_bot.plugins.dice")
    assert room.notes == ["stays!"]
    assert folder.modules()["my_bot.tools"] is tools


@pytest.mark.parametrize("broken", ["plugins.dice", "plugins._data"])
async def test_a_quick_fix_of_the_same_length_is_read_after_a_failure(
    room, folder, broken
) -> None:
    good = {
        "plugins.dice": DICE + "\n    from my_bot.plugins import _data\n",
        "plugins._data": "    SIZE = 5\n",
    }
    for name, text in good.items():
        folder.write(name, text + "    1 / 1")
    folder.write(broken, good[broken] + "    1 / 0")
    with pytest.raises(errors.PluginError, match="ZeroDivisionError"):
        await room.plugins.load_file("my_bot.plugins.dice")

    folder.write(broken, good[broken] + "    1 / 1")
    await room.plugins.load_file("my_bot.plugins.dice")


async def test_a_program_without_sources_keeps_its_files(room, folder) -> None:
    source = folder.write("plugins.dice", DICE)
    compiled = source.with_suffix(".pyc")
    py_compile.compile(source, cfile=compiled)
    source.unlink()
    for _ in range(2):
        await room.plugins.load_file("my_bot.plugins.dice")
        await room.plugins.unload("dice")
    assert compiled.exists()


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows deletes files in a folder that is only for reading",
)
async def test_a_file_that_nobody_may_write_can_unload(room, folder) -> None:
    folder.write("plugins.dice", DICE)
    await room.plugins.load_file("my_bot.plugins.dice")
    compiled = folder.root / "plugins" / "__pycache__"
    compiled.chmod(0o555)
    try:
        await room.plugins.unload("dice")
    finally:
        compiled.chmod(0o755)
    assert dict(room.plugins.loaded) == {}


async def test_the_program_itself_is_no_file(room, monkeypatch) -> None:
    main = sys.modules["__main__"]
    plugin = plugins.Plugin("main")
    monkeypatch.setattr(main, "plugin", plugin, raising=False)
    with pytest.raises(errors.PluginError, match=r"load\(plugin\)"):
        await room.plugins.load_file("__main__")
    assert sys.modules["__main__"] is main


# Folders.


async def test_a_folder_loads_in_the_order_of_the_needs(room, folder) -> None:
    folder.write("plugins.a_shop", file("shop", "bank", "database"))
    folder.write("plugins.b_bank", file("bank", "database"))
    folder.write("plugins.database.__init__", file("database"))
    folder.write("plugins.database.tables", "1 / 0  # No plugin.")
    folder.write("plugins._tools", "1 / 0  # A helper.")
    folder.write("plugins.z_other", file("other"))

    loaded = await room.plugins.load_folder("my_bot.plugins")

    assert room.notes.index("database") < room.notes.index("bank")
    assert room.notes.index("bank") < room.notes.index("shop")
    assert [plugin.name for plugin in loaded] == room.notes
    assert list(room.plugins.loaded) == room.notes
    assert len(room.notes) == 4


async def test_a_folder_without_init_works(room, folder) -> None:
    folder.write("more.dice", DICE)
    [plugin] = await room.plugins.load_folder("my_bot.more")
    assert plugin.name == "dice"


async def test_one_broken_file_stops_the_folder_and_all_are_named(
    room, folder
) -> None:
    folder.write("plugins.a", file("a"))
    folder.write("plugins.b", "1 / 0")
    folder.write("plugins.c", "x = 1")
    folder.write("plugins.d", file("d"))

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load_folder("my_bot.plugins")

    text = str(caught.value)
    assert text.startswith("Nothing in my_bot.plugins was loaded. ")
    assert "my_bot.plugins.b: ZeroDivisionError" in text
    assert "my_bot.plugins.c: There is no plugin in this file" in text
    assert isinstance(caught.value.__cause__, ExceptionGroup)
    assert room.notes == []
    assert folder.modules() == {}


async def test_a_folder_that_fails_halfway_unloads_its_plugins(
    room, folder
) -> None:
    await room.plugins.load(plugins.Plugin("before"))
    folder.write("plugins.a", file("a"))
    folder.write("plugins.b", file("b", "a"))
    folder.write("plugins.c", file("c", "b").replace("room.notes", "room.x"))

    with pytest.raises(errors.PluginError, match="plugin 'c' was not loaded"):
        await room.plugins.load_folder("my_bot.plugins")

    assert room.notes == ["a", "b", "-b", "-a"]
    assert list(room.plugins.loaded) == ["before"]
    assert folder.modules() == {}


async def test_a_folder_leaves_loaded_files_alone(room, folder) -> None:
    folder.write("plugins.a", file("a"))
    first = await room.plugins.load_file("my_bot.plugins.a")
    folder.write("plugins.b", file("b", "a"))
    [second] = await room.plugins.load_folder("my_bot.plugins")
    assert dict(room.plugins.loaded) == {"a": first, "b": second}
    assert await room.plugins.load_folder("my_bot.plugins") == []


async def test_an_empty_folder_is_a_mistake(room, folder) -> None:
    with pytest.raises(errors.PluginError, match="no file with a plugin"):
        await room.plugins.load_folder("my_bot.plugins")
    folder.write("plugins.dice", DICE)
    with pytest.raises(errors.PluginError, match="no file with a plugin"):
        await room.plugins.load_folder("my_bot.plugins.dice")


async def test_a_circle_of_needs_is_shown(room, folder) -> None:
    folder.write("plugins.a", file("a", "b"))
    folder.write("plugins.b", file("b", "c"))
    folder.write("plugins.c", file("c", "a"))
    folder.write("plugins.d", file("d", "a"))

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load_folder("my_bot.plugins")

    assert str(caught.value) == (
        "These plugins wait for each other: 'a' needs 'b' and 'b' needs 'c' "
        "and 'c' needs 'a'. Take one of the needs away."
    )
    assert room.notes == []


async def test_a_plugin_that_needs_itself_is_a_circle(room) -> None:
    with pytest.raises(errors.PluginError, match="'a' needs 'a'"):
        await room.plugins.load(plugins.Plugin("a", needs=["a"]))


async def test_a_folder_misses_what_nobody_has(room, folder) -> None:
    folder.write("plugins.a", file("a", "database"))
    folder.write("plugins.b", file("databse"))
    with pytest.raises(errors.PluginError, match="Did you mean databse"):
        await room.plugins.load_folder("my_bot.plugins")


async def test_two_files_with_one_name_stop_the_folder(room, folder) -> None:
    folder.write("plugins.a", file("same"))
    folder.write("plugins.b", file("same"))
    with pytest.raises(errors.PluginError, match=r"plugins\.a and my_bot"):
        await room.plugins.load_folder("my_bot.plugins")
    assert room.notes == []


@pytest.mark.parametrize("way", ["failure", "unload"])
async def test_a_second_try_of_a_folder_reads_each_file_once(
    room, folder, way
) -> None:
    # The shop stands first in the alphabet, and imports the bank.
    folder.write(
        "plugins.a_shop",
        """
        from my_bot.plugins import bank
        from phobos import plugins

        class Shop(plugins.Plugin):
            name = "shop"
            needs = ("bank",)
            bank = bank.Bank

        create = lambda room: Shop()
        """,
    )
    folder.write(
        "plugins.bank",
        """
        from phobos import plugins

        class Bank(plugins.Plugin):
            name = "bank"

            def __init__(self, room):
                self.room = room

            async def on_load(self, scope):
                if self.room.is_broken:
                    raise ConnectionError("no database")

        create = Bank
        """,
    )
    room.is_broken = way == "failure"
    if room.is_broken:
        with pytest.raises(errors.PluginError, match="no database"):
            await room.plugins.load_folder("my_bot.plugins")
        room.is_broken = False
    else:
        await room.plugins.load_folder("my_bot.plugins")
        await room.plugins.unload_all()

    bank, shop = await room.plugins.load_folder("my_bot.plugins")
    assert type(bank) is shop.bank


async def test_a_folder_inside_needs_an_init(room, folder) -> None:
    folder.write("plugins.dice", DICE)
    folder.write("plugins.music.player", file("player"))
    folder.write("plugins._old.player", file("player"))
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load_folder("my_bot.plugins")
    assert str(caught.value) == (
        "my_bot.plugins: The folder music has no __init__.py, so nothing in "
        "it would load. Add an empty one, or start its name with an "
        "underscore."
    )
    folder.write("plugins.music.__init__", file("music"))
    assert len(await room.plugins.load_folder("my_bot.plugins")) == 2
