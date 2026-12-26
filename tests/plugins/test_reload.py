"""A reload changes to the new code, or the old one goes on."""

import asyncio
import gc
import importlib.util
import os
import weakref

import pytest

import fake_discord
from phobos import errors
from phobos import plugins
from plugins import plugin_room

COUNTER = """
    from phobos import commands
    from phobos import events
    from phobos import listeners
    from phobos import plugins

    VERSION = "one"


    class Counter(plugins.Plugin):
        name = "counter"

        def __init__(self, room):
            self.room = room
            self.count = 0

        async def on_load(self, scope):
            self.room.notes.append(f"+{VERSION}")

        @listeners.listen(events.MessageCreate)
        async def hear(self, event):
            self.count += 1
            self.room.notes.append(f"{VERSION} {self.count}")

        def save(self):
            return {"count": self.count}

        def restore(self, state):
            self.count = state["count"]


    def create(room):
        return Counter(room)
"""
NEW = COUNTER.replace('"one"', '"two"')
FILE = "my_bot.plugins.counter"


async def load(room, folder, text: str = COUNTER) -> plugins.Plugin:
    folder.write("plugins.counter", text)
    return await room.plugins.load_file(FILE)


async def test_save_and_restore_carry_the_state_over(room, folder) -> None:
    old = await load(room, folder)
    await room.say("hi")
    await room.say("hi")

    folder.write("plugins.counter", NEW)
    new = await room.plugins.reload("counter")
    await room.say("hi")

    assert room.notes == ["+one", "one 1", "one 2", "+two", "two 3"]
    assert new is not old
    assert dict(room.plugins.loaded) == {"counter": new}
    assert room.leftovers() == [f"{type(new).__name__}.hear"]


async def test_a_quick_edit_of_the_same_length_runs_the_new_code(
    room, folder
) -> None:
    await load(room, folder)
    path = folder.write("plugins.counter", NEW)

    # Python would run the old code, because the time and the size are
    # the same. If not, this test proves nothing.
    spec = importlib.util.spec_from_file_location("other", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.VERSION == "one"

    await room.plugins.reload("counter")
    assert room.notes == ["+one", "+two"]

    # The same works after an unload.
    folder.write("plugins.counter", COUNTER)
    await room.plugins.unload("counter")
    await room.plugins.load_file(FILE)
    assert room.notes == ["+one", "+two", "+one"]


BROKEN = {
    "syntax": ("class Counter(", "def Counter(", "SyntaxError"),
    "import": ("from phobos import events", "import nothing", "No module nam"),
    "create": ("return Counter(room)", "return 1 / 0", "ZeroDivisionError"),
    "no return": ("return Counter(room)", "Counter(room)", "return missing"),
    "restore": ('state["count"]', 'state["sum"]', "KeyError: 'sum'"),
    "check": ('name = "counter"', "name = 5", "it has no name"),
    "needs": ('name = "counter"', 'name, needs = "counter", ["x"]', "'x'"),
}


@pytest.mark.parametrize("case", BROKEN)
async def test_if_the_new_version_is_broken_the_old_one_keeps_running(
    room, folder, case
) -> None:
    old = await load(room, folder)
    await room.say("hi")
    modules = folder.modules()
    before, after, text = BROKEN[case]
    folder.write("plugins.counter", NEW.replace(before, after))

    with pytest.raises(errors.PluginError, match=text) as caught:
        await room.plugins.reload("counter")

    assert str(caught.value).startswith((FILE, "'counter'"))
    assert str(caught.value).endswith("The old version still runs.")
    await room.say("hi")
    # The old one was never stopped, or it would say "+one" again.
    assert room.notes == ["+one", "one 1", "one 2"]
    assert dict(room.plugins.loaded) == {"counter": old}
    assert folder.modules() == modules
    assert modules["my_bot.plugins"].counter is modules[FILE]

    # After the mistake is gone, everything goes on.
    folder.write("plugins.counter", NEW)
    await room.plugins.reload("counter")
    await room.say("hi")
    assert room.notes[-2:] == ["+two", "two 3"]


async def test_if_the_new_version_does_not_load_the_old_one_comes_back(
    room, folder
) -> None:
    old = await load(room, folder)
    await room.say("hi")
    modules = folder.modules()
    broken = NEW.replace(
        'self.room.notes.append(f"+{VERSION}")',
        'self.room.notes.append("tries"); raise RuntimeError("no database")',
    )
    folder.write("plugins.counter", broken)

    with pytest.raises(errors.PluginError, match="no database") as caught:
        await room.plugins.reload("counter")

    assert str(caught.value) == (
        "The plugin 'counter' was not loaded. RuntimeError: no database. "
        "The old version still runs."
    )
    await room.say("hi")
    assert room.notes == ["+one", "one 1", "tries", "+one", "one 2"]
    assert dict(room.plugins.loaded) == {"counter": old}
    assert room.leftovers() == ["Counter.hear"]
    assert folder.modules() == modules


async def test_a_cancel_brings_the_old_version_back(
    room, folder, caplog
) -> None:
    await load(room, folder)
    slow = NEW.replace("        async def on_load", "        async def x")
    slow = slow.replace(
        "        def save",
        """        async def on_load(self, scope):
            import asyncio
            self.room.notes.append("slow")
            await asyncio.Event().wait()

        def save""",
    )
    folder.write("plugins.counter", slow)
    reloading = asyncio.create_task(room.plugins.reload("counter"))
    await fake_discord.until(lambda: "slow" in room.notes)

    reloading.cancel()
    await asyncio.wait([reloading])

    assert reloading.cancelled()
    await room.say("hi")
    assert room.notes == ["+one", "slow", "+one", "one 1"]
    assert "the old version runs again" in caplog.text


async def test_if_nothing_works_the_error_says_so(
    room, folder, caplog
) -> None:
    once = COUNTER.replace(
        'self.room.notes.append(f"+{VERSION}")',
        "self.room.notes.append(1 / len(self.room.can_load))",
    )
    room.can_load = [1]
    await load(room, folder, once)
    room.can_load = []

    with pytest.raises(errors.PluginError, match="plugin is not loaded"):
        await room.plugins.reload("counter")

    assert "old version of 'counter' did not come back" in caplog.text
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []
    assert FILE not in folder.modules()
    room.can_load = [1]
    await room.plugins.load_file(FILE)


async def test_nothing_keeps_the_old_version_alive(room, folder) -> None:
    old = weakref.ref(await load(room, folder))
    module = weakref.ref(folder.modules()[FILE])
    await room.say("hi")
    for text in (NEW, COUNTER, NEW):
        folder.write("plugins.counter", text)
        await room.plugins.reload("counter")
    gc.collect()

    assert old() is None
    assert module() is None
    assert len(gc.get_referrers(room.plugins.loaded["counter"])) < 10


async def test_a_reload_reads_a_package_with_everything_in_it(
    room, folder
) -> None:
    folder.write("tools", "WORD = 'old'")
    folder.write("plugins.music.words", "WORD = 'one'")
    folder.write("plugins.music.sound.__init__", "")
    folder.write("plugins.music.sound.loud", "WORD = 'one'")
    folder.write(
        "plugins.music.__init__",
        """
        from my_bot import tools
        from my_bot.plugins.music import words
        from my_bot.plugins.music.sound import loud
        from phobos import plugins

        def create(room):
            room.notes.append((tools.WORD, words.WORD, loud.WORD))
            return plugins.Plugin("music")
        """,
    )
    await room.plugins.load_file("my_bot.plugins.music")
    folder.write("tools", "WORD = 'new'")
    folder.write("plugins.music.words", "WORD = 'two'")
    folder.write("plugins.music.sound.loud", "WORD = 'two'")

    await room.plugins.reload("music")

    # What lies outside of the package stays as it was.
    assert room.notes == [("old", "one", "one"), ("old", "two", "two")]


async def test_objects_of_an_old_class_stay_old(room, folder) -> None:
    # The docstring of `save` warns about this.
    text = """
        from phobos import plugins

        class Point:
            version = "one"

        class Points(plugins.Plugin):
            name = "points"

            def __init__(self, room):
                self.room = room

            def save(self):
                return Point()

            def restore(self, state):
                same = isinstance(state, Point)
                self.room.notes.append((state.version, same))

        create = Points
    """
    folder.write("plugins.counter", text)
    await room.plugins.load_file(FILE)
    folder.write("plugins.counter", text.replace("one", "two"))
    await room.plugins.reload("points")
    assert room.notes == [("one", False)]


async def test_a_plugin_without_state_starts_from_zero(room, folder) -> None:
    text = COUNTER.replace('return {"count": self.count}', "return None")
    await load(room, folder, text)
    await room.say("hi")
    await room.plugins.reload("counter")
    await room.say("hi")
    assert room.notes == ["+one", "one 1", "+one", "one 1"]


async def test_the_new_version_can_have_another_name(room, folder) -> None:
    await load(room, folder)
    text = COUNTER.replace('name = "counter"', 'name = "counts"')
    folder.write("plugins.counter", text)
    await room.plugins.reload("counter")
    assert list(room.plugins.loaded) == ["counts"]

    await room.plugins.load(plugins.Plugin("other"))
    folder.write("plugins.counter", text.replace("counts", "other"))
    with pytest.raises(errors.PluginError, match="Two plugins have the name"):
        await room.plugins.reload("counts")
    assert list(room.plugins.loaded) == ["counts", "other"]


async def test_what_others_need_cannot_reload(room, folder) -> None:
    await load(room, folder)
    await room.plugins.load(plugins.Plugin("stats", needs=["counter"]))

    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.reload("counter")

    assert str(caught.value) == (
        "'counter' cannot be reloaded, because 'stats' needs it. Unload "
        "'stats' first."
    )
    assert room.notes == ["+one"]


async def test_only_what_has_a_file_can_reload(room) -> None:
    await room.plugins.load(plugins.Plugin("dice"))
    with pytest.raises(errors.PluginError, match="loaded as an object"):
        await room.plugins.reload("dice")
    with pytest.raises(errors.PluginError, match="Did you mean dice"):
        await room.plugins.reload("dices")


async def test_a_command_can_reload_its_own_plugin(room, folder) -> None:
    text = COUNTER.replace(
        "        def save",
        """        def provide_commands(self):
            @commands.command()
            async def again(context):
                '''Reload.'''
                await self.room.plugins.reload("counter")
                await context.respond(f"{VERSION} is over")

            return [again]

        def save""",
    )
    await load(room, folder, text)
    folder.write("plugins.counter", text.replace('"one"', '"two"'))
    async with asyncio.timeout(3):
        assert (await room.use("again"))["content"] == "one is over"
    assert room.notes == ["+one", "+two"]


async def test_a_job_that_reloads_its_own_plugin_changes_nothing(
    room, folder, caplog
) -> None:
    # The job ends with the old version, and so does the reload.
    text = COUNTER.replace(
        'self.room.notes.append(f"+{VERSION}")',
        """self.room.notes.append(f"+{VERSION}")
            self.room.scope = scope""",
    )
    old = await load(room, folder, text)
    folder.write("plugins.counter", NEW)
    job = room.scope.spawn(room.plugins.reload("counter"))
    async with asyncio.timeout(3):
        await asyncio.wait([job])

    assert job.cancelled()
    assert dict(room.plugins.loaded) == {"counter": old}
    assert room.notes == ["+one", "+one"]
    assert "the old version runs again" in caplog.text


async def test_a_deleted_file_stops_nothing(room, folder) -> None:
    await load(room, folder)
    os.remove(folder.root / "plugins" / "counter.py")
    with pytest.raises(errors.PluginError, match="There is no such file"):
        await room.plugins.reload("counter")
    await room.say("hi")
    assert room.notes == ["+one", "one 1"]


async def test_a_reload_and_an_unload_wait_for_each_other(
    room, folder
) -> None:
    await load(room, folder)
    async with asyncio.TaskGroup() as group:
        group.create_task(room.plugins.reload("counter"))
        group.create_task(room.plugins.reload("counter"))
        group.create_task(room.plugins.unload("counter"))
    assert dict(room.plugins.loaded) == {}
    assert room.leftovers() == []
    assert room.notes == ["+one"] * 3
    await plugin_room.settle()


# What people do at the moment of a reload.

BANK = """
    import asyncio

    from phobos import commands
    from phobos import errors
    from phobos import events
    from phobos import listeners
    from phobos import plugins


    class Bank(plugins.Plugin):
        name = "bank"

        def __init__(self, room):
            self.room = room
            self.coins = 0

        async def on_load(self, scope):
            await self.room.connect()

        def provide_commands(self):
            @commands.command()
            async def add(context):
                '''Add coins.'''
                await self.earn()
                await context.respond(f"You have {self.coins} coins")

            @commands.command()
            async def renew(context):
                '''Reload this.'''
                self.room.notes.append("renewing")
                await self.room.may_end.wait()
                await self.room.plugins.reload("bank")
                await context.respond("Renewed")

            return [add, renew]

        @listeners.listen(events.MessageCreate)
        async def hear(self, event):
            self.room.notes.append(event.content)
            if event.content == "earn":
                await self.earn()

        async def earn(self):
            self.room.notes.append("working")
            try:
                await self.room.may_end.wait()
            finally:
                self.coins += 100

        def save(self):
            return self.coins

        def restore(self, coins):
            if coins == self.room.bad_number:
                raise ValueError("a bad number")
            self.coins = coins


    create = Bank
"""


@pytest.fixture
async def bank(room, folder) -> plugins.Plugin:
    async def connect() -> None: ...

    room.connect = connect
    room.may_end = asyncio.Event()
    room.bad_number = None
    folder.write("plugins.bank", BANK)
    return await room.plugins.load_file("my_bot.plugins.bank")


@pytest.mark.parametrize("way", ["command", "handler"])
async def test_what_a_running_command_changes_is_handed_over(
    room, bank, way
) -> None:
    if way == "command":
        using = asyncio.create_task(room.use("add"))
    else:
        using = asyncio.create_task(room.say("earn"))
    await fake_discord.until(lambda: "working" in room.notes)
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    await plugin_room.settle()
    assert not reloading.done()

    room.may_end.set()
    new = await reloading
    answer = await using

    if way == "command":
        assert answer["content"] == "You have 100 coins"
    assert new is not bank
    assert new.coins == 100


async def test_nobody_misses_anything_while_a_command_finishes(
    room, bank
) -> None:
    using = asyncio.create_task(room.use("add"))
    await fake_discord.until(lambda: "working" in room.notes)
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    await plugin_room.settle()

    room.send("MESSAGE_CREATE", room.ada.write("hello"))
    await plugin_room.settle()
    assert "hello" in room.notes

    room.may_end.set()
    await asyncio.gather(using, reloading)


async def test_a_command_that_never_ends_does_not_stop_a_reload(
    room, bank, folder, caplog
) -> None:
    manager = plugins.PluginManager(
        room, dispatcher=room.dispatcher, commands=room.commands, patience=0.1
    )
    await room.plugins.unload("bank")
    await manager.load_file("my_bot.plugins.bank")
    room.send("MESSAGE_CREATE", room.ada.write("earn"))
    await fake_discord.until(lambda: "working" in room.notes)

    new = await manager.reload("bank")

    # It was stopped, and what it did at its end counts too.
    assert caplog.text.count("It was stopped") == 1
    assert new.coins == 100
    await manager.unload_all()


async def test_a_reload_gives_up_on_what_ignores_the_stop(
    room, folder, caplog
) -> None:
    text = COUNTER.replace(
        "            self.count += 1",
        """            import asyncio
            import contextlib
            self.count += 1
            while event.content == "wait" and not self.room.may_end.is_set():
                with contextlib.suppress(asyncio.CancelledError):
                    await self.room.may_end.wait()""",
    )
    room.may_end = asyncio.Event()
    folder.write("plugins.counter", text)
    manager = plugins.PluginManager(
        room, dispatcher=room.dispatcher, patience=0.01
    )
    await manager.load_file(FILE)
    room.send("MESSAGE_CREATE", room.ada.write("wait"))
    await plugin_room.settle()

    new = await manager.reload("counter")

    assert new.count == 1
    # The second time, nobody waits for it any more.
    assert caplog.text.count("still runs") == 1
    room.may_end.set()
    await room.say("hi")
    assert room.notes[-1] == "one 2"
    await manager.unload_all()


async def test_a_busy_plugin_can_reload(room, folder, caplog) -> None:
    text = COUNTER.replace(
        "            self.count += 1",
        """            import asyncio
            await asyncio.sleep(0.02)
            self.count += 1""",
    )
    folder.write("plugins.counter", text)
    manager = plugins.PluginManager(
        room, dispatcher=room.dispatcher, patience=0.5
    )
    await manager.load_file(FILE)

    async def talk() -> None:
        # Somebody always waits for an answer, so there is no quiet moment.
        while True:
            room.send("MESSAGE_CREATE", room.ada.write("hi"))
            await asyncio.sleep(0.005)

    talking = asyncio.create_task(talk())
    await fake_discord.until(lambda: "one 1" in room.notes)
    new = await manager.reload("counter")
    talking.cancel()
    await room.dispatcher.finish()

    # Everything that was heard counts, nothing was stopped, and what
    # came too late makes no noise.
    heard = [each for each in room.notes if each.startswith("one ")]
    assert new.count == len(heard) == int(heard[-1].split()[1])
    assert caplog.records == []
    await manager.unload_all()


async def test_the_old_version_opens_again_if_the_state_does_not_fit(
    room, bank
) -> None:
    room.bad_number = 100
    using = asyncio.create_task(room.use("add"))
    await fake_discord.until(lambda: "working" in room.notes)
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    room.may_end.set()
    with pytest.raises(errors.PluginError, match="old version still runs"):
        await reloading
    await using

    assert dict(room.plugins.loaded) == {"bank": bank}
    assert (await room.use("add"))["content"] == "You have 200 coins"
    await room.say("hello")
    assert room.notes[-1] == "hello"


async def test_a_cancel_while_a_command_finishes_changes_nothing(
    room, bank
) -> None:
    using = asyncio.create_task(room.use("add"))
    await fake_discord.until(lambda: "working" in room.notes)
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    await plugin_room.settle()
    reloading.cancel()
    await asyncio.wait([reloading])
    assert reloading.cancelled()

    room.may_end.set()
    assert (await using)["content"] == "You have 100 coins"
    assert dict(room.plugins.loaded) == {"bank": bank}
    await room.say("hello")
    assert room.notes[-1] == "hello"


async def test_two_people_can_reload_at_the_same_moment(
    room, bank, caplog
) -> None:
    # Each command waits for the manager. A reload that waited for the
    # other command would never end.
    await room.upload()
    people = [room.person(plugin_room.SERVER) for _ in range(2)]
    async with asyncio.timeout(3):  # Less than its patience.
        for person in people:
            room.send("INTERACTION_CREATE", person.use("renew"))
        await fake_discord.until(lambda: room.notes.count("renewing") == 2)
        room.may_end.set()
        await room.dispatcher.finish()

    for person in people:
        assert person.answer["message"]["content"] == "Renewed"
    assert caplog.records == []
    assert room.leftovers().count("add") == 1


async def test_one_cancel_ends_a_reload_when_nothing_can_start(
    room, folder, caplog
) -> None:
    manager = plugins.PluginManager(room, patience=0.01)

    async def connect() -> None: ...

    async def wait() -> None:
        room.notes.append("waits")
        await asyncio.Event().wait()

    room.connect, room.bad_number = connect, None
    text = BANK.replace("@listeners.listen(events.MessageCreate)", "")
    text = text.replace("def provide_commands", "def _commands")
    folder.write("plugins.bank", text)
    await manager.load_file("my_bot.plugins.bank")

    room.connect = wait
    reloading = asyncio.create_task(manager.reload("bank"))
    await fake_discord.until(lambda: "waits" in room.notes)
    reloading.cancel()
    async with asyncio.timeout(3):
        await asyncio.wait([reloading])

    assert reloading.cancelled()
    assert room.notes == ["waits", "waits"]  # The new one, and the old one.
    assert dict(manager.loaded) == {}
    assert "old version of 'bank' did not come back" in caplog.text


async def test_a_second_cancel_is_in_the_log(room, bank, caplog) -> None:
    async def wait() -> None:
        room.notes.append("waits")
        await asyncio.Event().wait()

    room.connect = wait
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    for count in (1, 2):
        await fake_discord.until(lambda: room.notes.count("waits") == count)  # noqa: B023
        reloading.cancel()
    await asyncio.wait([reloading])

    assert reloading.cancelled()
    assert dict(room.plugins.loaded) == {}
    assert "old version of 'bank' did not come back" in caplog.text


async def test_a_cancel_counts_while_the_old_version_comes_back(
    room, bank, caplog
) -> None:
    async def connect() -> None:
        room.notes.append("connects")
        if room.notes.count("connects") == 1:
            raise ConnectionError("no database")
        await asyncio.Event().wait()

    room.connect = connect
    reloading = asyncio.create_task(room.plugins.reload("bank"))
    await fake_discord.until(lambda: room.notes.count("connects") == 2)
    reloading.cancel()
    await asyncio.wait([reloading])

    assert reloading.cancelled()
    assert dict(room.plugins.loaded) == {}
    assert "old version of 'bank' did not come back" in caplog.text
