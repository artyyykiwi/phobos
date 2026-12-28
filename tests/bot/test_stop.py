"""`app.stop()` and `app.spawn()`: the bot ends itself, and nothing hangs."""

import asyncio
import contextlib
import datetime
import gc
import logging
import threading
from unittest import mock
import warnings
import weakref

import pytest

from bot import bot_room
from bot import programs
import fake_discord
from phobos import bot
from phobos import errors
from phobos import events
from phobos import plugins

HOUR = datetime.timedelta(hours=1)


@pytest.fixture(autouse=True)
def no_warnings():
    """Fails when Python says that nobody waited for a coroutine."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield
        gc.collect()
    assert [str(each.message) for each in caught] == []


async def forever() -> None:
    await asyncio.Event().wait()


async def finish(running: asyncio.Task[None]) -> None:
    """Waits until the bot has ended by itself, without an error."""
    # A timeout around `await running` would cancel it, and so end it.
    await asyncio.wait([running], timeout=5)
    assert running.done()
    running.result()
    assert not running.cancelling()


# Stop


async def test_a_command_can_stop_the_bot(room, caplog) -> None:
    caplog.set_level(logging.INFO)
    app = room.make_bot()
    notes: list[str] = []

    @app.command()
    async def leave(context: bot.Context) -> None:
        """Stop the bot."""
        app.stop()
        app.stop()
        # The bot is still online, and waits for this.
        await asyncio.sleep(0.05)
        await context.respond("Bye!")
        notes.append("answered")

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes, slow=0.05))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare) as running:
        await fake_discord.until(room.uploads)
        answer = await room.do(ada.use("leave"))
        await finish(running)
        app.stop()  # It has ended already.

    assert answer["message"]["content"] == "Bye!"
    assert set(notes) == {"one loads", "one unloads", "answered"}
    assert room.discord.connection.close_code == 1000
    said = [line for line in caplog.messages if "app.stop()" in line]
    assert said == ["The bot ends, because app.stop() was called"]
    assert "ERROR" not in caplog.text


async def test_another_thread_can_stop_the_bot(room, monkeypatch) -> None:
    app = room.make_bot()
    # Only this wakes a loop that sleeps. Everything else would wait for
    # the next thing that happens, such as a heartbeat.
    loop = asyncio.get_running_loop()
    wake = mock.Mock(wraps=loop.call_soon_threadsafe)

    async with room.running(app) as running:
        await fake_discord.until(lambda: app.is_connected)
        with monkeypatch.context() as change:
            change.setattr(loop, "call_soon_threadsafe", wake)
            thread = threading.Thread(target=app.stop)
            thread.start()
            await finish(running)
            thread.join()

    assert wake.called
    assert room.discord.connection.close_code == 1000


async def test_stop_before_the_start_is_a_mistake(room) -> None:
    app = room.make_bot()

    with pytest.raises(errors.NotConnectedError, match="has not started"):
        app.stop()
    # It changes nothing.
    async with room.running(app) as running:
        await fake_discord.until(lambda: app.is_connected)
        assert not running.done()


@pytest.mark.parametrize("way", ["waits", "returns", "goes on"])
async def test_what_prepares_the_bot_can_stop_it(room, way, caplog) -> None:
    caplog.set_level(logging.INFO)
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes))
        app.stop()
        if way == "waits":
            await forever()
        if way == "goes on":
            with contextlib.suppress(asyncio.CancelledError):
                await forever()

    async with asyncio.timeout(5):
        await app.start(prepare)

    task = asyncio.current_task()
    assert task is not None
    assert not task.cancelling()
    assert notes == ["one loads", "one unloads"]
    assert room.discord.connections == []
    assert "The bot ends, because app.stop() was called" in caplog.messages


async def test_a_cancel_from_outside_is_never_hidden(room) -> None:
    app = room.make_bot()

    async with room.running(app) as running:
        await fake_discord.until(lambda: app.is_connected)
        app.stop()
        running.cancel()
        async with asyncio.timeout(5):
            await asyncio.wait([running])

    assert running.cancelled()
    assert room.discord.connection.close_code == 1000


async def test_stop_does_not_cut_off_the_goodbye(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes))

    @app.listen
    async def slow(event: events.MessageCreate) -> None:
        notes.append("heard")
        await fake_discord.until(lambda: "stopped" in notes)
        await asyncio.sleep(0.05)
        notes.append("finished")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare) as running:
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: "heard" in notes)
        running.cancel()
        await fake_discord.until(lambda: "one unloads" in notes)
        app.stop()
        notes.append("stopped")
        async with asyncio.timeout(5):
            await asyncio.wait([running])

    assert notes[-1] == "finished"
    assert running.cancelled()
    assert running.cancelling() == 1
    assert room.discord.connection.close_code == 1000


async def test_an_error_at_the_end_wins_over_the_stop(room) -> None:
    app = room.make_bot()

    async def prepare() -> None:
        app.stop()
        try:
            await forever()
        finally:
            raise LookupError("no such file")

    with pytest.raises(LookupError, match="no such file"):
        await app.start(prepare)

    task = asyncio.current_task()
    assert task is not None
    assert not task.cancelling()


async def test_stop_after_the_loop_was_closed_does_nothing(
    room, monkeypatch
) -> None:
    def refuse(*_: object) -> None:
        raise RuntimeError("Event loop is closed")

    app = room.make_bot()
    async with room.running(app):
        with monkeypatch.context() as change:
            loop = asyncio.get_running_loop()
            change.setattr(loop, "call_soon_threadsafe", refuse)
            app.stop()


PROGRAM = """
import asyncio
import os

from phobos import bot
from phobos import events

app = bot.Bot()


async def last():
    try:
        await asyncio.sleep(60)
    finally:
        print("The job has saved", flush=True)


@app.listen
async def greet(event: bot.Started) -> None:
    app.spawn(last())
    app.spawn(leave(), after=0.05)


async def leave() -> None:
    app.stop()
    raise LookupError("The last error")


app.run()
print("The program goes on", flush=True)
"""


async def test_a_whole_program_ends_and_loses_no_line(room, tmp_path) -> None:
    file = tmp_path / "main.py"
    file.write_text(PROGRAM)

    async with programs.running(room, file) as program:
        assert await program.wait() == 0

    for line in (
        "The bot ends, because app.stop() was called",
        "The job leave failed",
        "LookupError: The last error",
        "The job has saved",
        "The bot has ended",
        "The program goes on",
    ):
        assert line in program.written
    assert "never awaited" not in program.written
    assert room.discord.connection.close_code == 1000


# Spawn


async def test_a_job_runs_beside_the_bot_and_ends_with_it(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def watch() -> None:
        notes.append("starts")
        try:
            await forever()
        finally:
            # The bot is still online, so a job can say goodbye.
            await app.rest.send_message(5, "bye")
            assert room.discord.connection.close_code is None
            notes.append("ends")

    async with room.running(app):
        job = app.spawn(watch(), name="the watch")
        assert job.get_name() == "the watch"
        await fake_discord.until(lambda: notes)

    assert notes == ["starts", "ends"]
    assert room.said() == ["bye"]


async def test_a_job_can_start_while_the_bot_gets_ready(room) -> None:
    app = room.make_bot()

    async def count() -> int:
        return 5

    found = []

    async def prepare() -> None:
        found.append(await app.spawn(count()))
        found.append(await app.spawn(count(), after=0.01))

    async with room.running(app, prepare):
        assert found == [5, 5]


async def test_nobody_keeps_a_job_that_is_done(room) -> None:
    app = room.make_bot()

    async def work() -> None: ...

    async with room.running(app):
        job = app.spawn(work())
        await job
        await asyncio.sleep(0)
        known = weakref.ref(job)
        del job
        gc.collect()

        assert known() is None


@pytest.mark.parametrize("after", [HOUR, 3600, None])
async def test_a_job_that_never_ran_leaves_nothing_behind(
    room, after, caplog
) -> None:
    app = room.make_bot()

    async with room.running(app):
        job = app.spawn(forever(), after=after)

    assert job.cancelled()
    assert "ERROR" not in caplog.text


async def test_the_error_of_a_job_goes_to_the_log(room, caplog) -> None:
    app = room.make_bot()

    async def breaks() -> None:
        raise LookupError("no signal")

    async with room.running(app) as running:
        job = app.spawn(breaks())
        await asyncio.wait([job])
        await fake_discord.until(lambda: "breaks failed" in caplog.text)
        assert not running.done()

    assert "no signal" in caplog.text


async def test_a_job_that_fails_while_the_bot_ends_is_in_the_log(
    room, caplog
) -> None:
    app = room.make_bot()

    async def breaks() -> None:
        try:
            await forever()
        finally:
            raise LookupError("no disk")

    async with room.running(app):
        app.spawn(breaks())
        await asyncio.sleep(0)

    assert "breaks failed" in caplog.text
    assert "no disk" in caplog.text


async def test_a_job_that_never_ends_does_not_hold_up_the_bot(
    room, caplog, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.bot.jobs._PATIENCE", 0.05)
    app = room.make_bot()
    can_end = asyncio.Event()

    async def stubborn() -> None:
        while not can_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await can_end.wait()

    async with room.running(app):
        job = app.spawn(stubborn())
        quick = app.spawn(forever())
        await asyncio.sleep(0)

    was_running = not job.done()
    can_end.set()  # First, or a mistake here would never end.
    await job
    assert was_running
    assert quick.cancelled()
    assert "stubborn was cancelled, but it still runs" in caplog.text


async def test_nobody_can_start_a_job_in_a_bot_that_does_not_run(room) -> None:
    app = room.make_bot()

    def spawn() -> None:
        with pytest.raises(errors.NotConnectedError, match="only while"):
            app.spawn(forever())
        with pytest.raises(errors.NotConnectedError, match="only while"):
            app.spawn(forever(), after=5)

    spawn()
    async with room.running(app):
        thread = asyncio.to_thread(spawn)
        await thread
        job = app.spawn(forever())
    spawn()

    assert job.cancelled()


async def test_a_handler_that_still_works_can_start_a_last_job(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def save() -> None:
        notes.append("saved")

    @app.listen
    async def slow(event: events.MessageCreate) -> None:
        notes.append("heard")
        await fake_discord.until(lambda: "one unloads" in notes)
        await app.spawn(save())

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("one", notes))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare):
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: "heard" in notes)

    assert notes[-1] == "saved"


async def test_a_wrong_job_raises_at_once(room) -> None:
    app = room.make_bot()

    async with room.running(app):
        with pytest.raises(ValueError, match="forever is no coroutine"):
            app.spawn(forever)
        with pytest.raises(ValueError, match="after="):
            app.spawn(forever(), after=-1)


async def test_a_job_that_on_load_starts_can_load_a_plugin(
    room, caplog
) -> None:
    app = room.make_bot()
    main = plugins.Plugin("main")

    @main.when_loaded
    async def load(scope: plugins.Scope) -> None:
        for name, spawn in (("one", scope.spawn), ("two", app.spawn)):
            spawn(app.plugins.load(plugins.Plugin(name)))
        await asyncio.sleep(0)  # The jobs come while it still loads.

    async with room.running(app):
        await app.plugins.load(main)
        await fake_discord.until(lambda: len(app.plugins.loaded) > 2)

    assert "ERROR" not in caplog.text


async def test_a_job_of_a_plugin_can_start_later(room) -> None:
    app = room.make_bot()
    notes: list[str] = []
    plugin = plugins.Plugin("some")

    async def save(name: str) -> None:
        notes.append(name)

    @plugin.when_loaded
    async def load(scope: plugins.Scope) -> None:
        scope.spawn(save("soon"), after=0.01)
        scope.spawn(save("never"), after=HOUR)
        with pytest.raises(ValueError, match="after="):
            scope.spawn(save("never"), after=float("nan"))

    async with room.running(app):
        await app.plugins.load(plugin)
        await fake_discord.until(lambda: notes)
        await app.plugins.unload("some")

    assert notes == ["soon"]
