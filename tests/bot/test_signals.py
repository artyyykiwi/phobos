"""Ctrl+C and SIGTERM end a real process in a clean way."""

import asyncio
import contextlib
import inspect
import logging
import signal
import sys
import threading

import pytest

from bot import bot_room
from bot import programs
import fake_discord
from phobos import bot
from phobos import errors

PROGRAM = """
import asyncio
import contextlib
import logging
import os
import time

from phobos import bot
from phobos import events
from phobos import plugins
from phobos.bot import signals


class Greeter(plugins.Plugin):
    name = "greeter"

    async def on_load(self, scope):
        await scope.enter(self.note())

    @contextlib.asynccontextmanager
    async def note(self):
        yield
        print("The plugin unloads", flush=True)
        GOODBYE
        print("The plugin is gone", flush=True)


async def forgotten(seconds):
    try:
        await asyncio.sleep(60)
    finally:
        await asyncio.sleep(seconds)
        print("The forgotten task has saved", flush=True)


async def stubborn():
    while True:
        try:
            await asyncio.sleep(60)
        except:
            print("An error, I go on", flush=True)


app = bot.Bot(os.environ["DISCORD_TOKEN"])
tasks = []


@app.listen()
async def on_ready(event: events.Ready):
    print("Ready", flush=True)


@app.listen()
async def on_message(event: events.MessageCreate):
    print("The handler works", flush=True)
    if event.content == "block":
        # On Python 3.14, a signal that comes right before a long sleep
        # has to wait until the sleep is over.
        while True:
            time.sleep(0.01)
    if event.content == "never end":
        await stubborn()
    if event.content == "forget":
        tasks.append(asyncio.create_task(forgotten(0.2)))
    if event.content == "forget a stubborn one":
        signals._PATIENCE = 0.1
        tasks.append(asyncio.create_task(stubborn(), name="my own task"))


logging.basicConfig()
app.run(lambda: app.plugins.load(Greeter()))
asyncio.run(asyncio.sleep(0))  # Now nothing else keeps the old loop.
print("The program goes on", flush=True)
"""

CTRL_C = pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows sends Ctrl+C to every program of the console at once",
)

BOTH = [signal.SIGTERM, pytest.param(signal.SIGINT, marks=CTRL_C)]

A_NEW_PRESS = 1.3
"""The seconds after which a signal is no echo of the last one."""


@pytest.fixture
def write_program(tmp_path):
    """Returns a function that writes the program into a file.

    It takes what the plugin does at its end.
    """

    def write(goodbye: str = "pass") -> str:
        file = tmp_path / "program.py"
        file.write_text(PROGRAM.replace("GOODBYE", goodbye), encoding="utf-8")
        return str(file)

    return write


def list_end(program: programs.Program) -> list[str]:
    """Returns the last three lines."""
    return program.written.splitlines()[-3:]


CALM = ["The plugin unloads", "The plugin is gone", "The program goes on"]


@pytest.mark.parametrize("number", BOTH)
async def test_a_process_that_gets_a_signal_unloads_and_closes_with_1000(
    room, write_program, number
) -> None:
    async with programs.running(room, write_program()) as program:
        await program.read_until("Ready")
        program.send_signal(number)
        code = await program.wait()

    assert code == 0
    assert list_end(program) == CALM
    assert "Traceback" not in program.written
    assert room.discord.connection.close_code == 1000


@pytest.mark.parametrize("number", BOTH)
async def test_the_echo_of_a_signal_does_not_cut_off_the_goodbye(
    room, write_program, number
) -> None:
    # `uv run` passes on what the whole group of processes got already.
    goodbye = "await asyncio.sleep(0.5)"
    async with programs.running(room, write_program(goodbye)) as program:
        await program.read_until("Ready")
        for _ in range(3):
            program.send_signal(number)
            await asyncio.sleep(0.001)  # Or the system makes one of them.
        code = await program.wait()

    assert code == 0
    assert list_end(program) == CALM
    assert room.discord.connection.close_code == 1000


async def test_only_ctrl_c_can_end_a_slow_goodbye(room, write_program) -> None:
    goodbye = "await asyncio.sleep(2.5)"
    async with programs.running(room, write_program(goodbye)) as program:
        await program.read_until("Ready")
        program.send_signal(signal.SIGTERM)
        await asyncio.sleep(A_NEW_PRESS)
        program.send_signal(signal.SIGTERM)
        code = await program.wait()

    assert code == 0
    assert list_end(program) == CALM


@CTRL_C
async def test_a_second_ctrl_c_ends_every_slow_step_at_once(
    room, write_program
) -> None:
    goodbye = """try:
            await asyncio.sleep(60)
        finally:
            await asyncio.sleep(60)  # It needs one more cancel."""
    async with programs.running(room, write_program(goodbye)) as program:
        await program.read_until("Ready")
        program.send_signal(signal.SIGINT)
        await program.read_until("The plugin unloads")
        await asyncio.sleep(A_NEW_PRESS)
        program.send_signal(signal.SIGINT)
        code = await program.wait()

    assert code == 0
    assert "stops at once" in program.written
    assert "The plugin is gone" not in program.written
    assert "go on after every cancel" not in program.written
    assert program.written.endswith("The program goes on\n")


@CTRL_C
@pytest.mark.parametrize(
    ("text", "goodbye"),
    [("block", "pass"), ("hello", "time.sleep(60)")],
    ids=["a handler", "a goodbye"],
)
async def test_a_second_ctrl_c_breaks_code_that_blocks_everything(
    room, write_program, text, goodbye
) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, write_program(goodbye)) as program:
        await program.read_until("Ready")
        await room.discord.send("MESSAGE_CREATE", ada.write(text))
        await program.read_until("The handler works")
        program.send_signal(signal.SIGINT)
        await asyncio.sleep(A_NEW_PRESS)
        program.send_signal(signal.SIGINT)
        code = await program.wait()

    assert code != 0
    assert "KeyboardInterrupt" in program.written
    assert "The plugin unloads" in program.written
    # Everything else still ends calmly.
    assert "stops at once" not in program.written
    assert room.discord.connection.close_code == 1000


@CTRL_C
async def test_a_handler_that_swallows_every_cancel_cannot_stay_for_ever(
    room, write_program
) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, write_program()) as program:
        await program.read_until("Ready")
        await room.discord.send("MESSAGE_CREATE", ada.write("never end"))
        await program.read_until("The handler works")
        program.send_signal(signal.SIGINT)
        await asyncio.sleep(A_NEW_PRESS)
        program.send_signal(signal.SIGINT)
        code = await program.wait()

    assert code == 0
    assert "leaves them behind: on_message." in program.written
    assert program.written.endswith("The program goes on\n")
    assert room.discord.connection.close_code == 1000


@CTRL_C
async def test_a_second_ctrl_c_also_ends_a_goodbye_that_never_ends(
    room, write_program
) -> None:
    goodbye = "await stubborn()"
    async with programs.running(room, write_program(goodbye)) as program:
        await program.read_until("Ready")
        program.send_signal(signal.SIGINT)
        await asyncio.sleep(A_NEW_PRESS)
        program.send_signal(signal.SIGINT)
        code = await program.wait()

    assert code == 0
    assert "leaves them behind: " in program.written
    assert program.written.endswith("The program goes on\n")


async def test_a_task_that_swallows_every_cancel_is_left_behind(
    room, write_program
) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, write_program()) as program:
        await program.read_until("Ready")
        for text in ("forget a stubborn one", "hello"):
            await room.discord.send("MESSAGE_CREATE", ada.write(text))
        await program.read_until("The handler works\nThe handler works")
        program.send_signal(signal.SIGTERM)
        code = await program.wait()

    assert code == 0
    assert "leaves them behind: my own task." in program.written
    assert program.written.endswith("The program goes on\n")


async def test_a_forgotten_task_gets_some_time_to_end(
    room, write_program
) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, write_program()) as program:
        await program.read_until("Ready")
        for text in ("forget", "hello"):
            await room.discord.send("MESSAGE_CREATE", ada.write(text))
        await program.read_until("The handler works\nThe handler works")
        program.send_signal(signal.SIGTERM)
        code = await program.wait()

    assert code == 0
    assert "The forgotten task has saved" in program.written
    assert "behind" not in program.written


async def test_a_refused_token_ends_the_process_and_says_what_to_do(
    room, write_program
) -> None:
    token = "wrong-token"
    async with programs.running(room, write_program(), token=token) as program:
        code = await program.wait()

    assert code == 1
    assert "The plugin is gone" in program.written
    assert "Copy it again from the developer portal" in program.written
    assert token not in program.written


@pytest.fixture
def old_handlers():
    """Puts strange handlers in place, and expects to find them again."""
    numbers = (signal.SIGINT, signal.SIGTERM)
    before = {number: signal.getsignal(number) for number in numbers}
    marks = {number: lambda *_: None for number in numbers}
    for number, handler in marks.items():
        signal.signal(number, handler)
    yield marks
    now = {number: signal.getsignal(number) for number in numbers}
    for number, handler in before.items():
        signal.signal(number, handler)
    assert now == marks


def test_run_gives_the_signals_back(old_handlers) -> None:
    app = bot.Bot(bot_room.TOKEN)

    async def prepare() -> None:
        assert signal.getsignal(signal.SIGTERM) not in old_handlers.values()
        raise LookupError("no database")

    with pytest.raises(LookupError):
        app.run(prepare)


def test_a_signal_while_the_bot_is_prepared_ends_it_too(old_handlers) -> None:
    app = bot.Bot(bot_room.TOKEN)
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        signal.raise_signal(signal.SIGTERM)
        await fake_discord.until(lambda: False, seconds=30)

    app.run(prepare)  # It connects to nothing, and it raises nothing.

    assert notes == ["first loads", "first unloads"]


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT])
def test_a_signal_while_a_timeout_ends_is_not_lost(
    old_handlers, caplog, number
) -> None:
    app = bot.Bot(bot_room.TOKEN)
    notes: list[str] = []

    async def connect() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            signal.raise_signal(number)
            await asyncio.sleep(0.1)  # Closing takes a moment.
            notes.append("closed")

    async def prepare() -> None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(0.01):
                await connect()
        notes.append("starts without a database")
        await fake_discord.until(lambda: False, seconds=3)

    with caplog.at_level(logging.INFO):
        app.run(prepare)  # It connects to nothing, and it raises nothing.

    assert notes == ["closed", "starts without a database"]
    assert caplog.text.count("The bot ends. Press Ctrl+C again") == 1


def test_who_takes_back_the_cancel_can_still_clean_up(old_handlers) -> None:
    app = bot.Bot(bot_room.TOKEN)
    notes: list[str] = []

    async def save(name: str) -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Python's own pages say so, for those who go on after it.
            asyncio.current_task().uncancel()
            await asyncio.sleep(0.3)
            notes.append(name)
            asyncio.current_task().cancel()
            await asyncio.sleep(0)

    async def prepare() -> None:
        tasks.append(asyncio.create_task(save("forgotten task")))
        asyncio.get_running_loop().call_soon(
            signal.raise_signal, signal.SIGTERM
        )
        await save("prepare")

    tasks: list[asyncio.Task[None]] = []
    app.run(prepare)

    assert notes == ["prepare", "forgotten task"]


def test_run_works_in_another_thread_without_signals() -> None:
    app = bot.Bot(bot_room.TOKEN)
    caught = []

    async def prepare() -> None:
        raise LookupError("no database")

    def work() -> None:
        with pytest.raises(LookupError):
            app.run(prepare)
        caught.append("no database")

    thread = threading.Thread(target=work)
    thread.start()
    thread.join(timeout=10)

    assert caught == ["no database"]


def test_run_shows_a_mistake_at_once() -> None:
    app = bot.Bot(bot_room.TOKEN)

    work = app.plugins.load_folder("my_bot.plugins")

    with pytest.raises(errors.StartError, match="lambda"):
        app.run(work)
    # Otherwise Python would warn about it, and hide the real mistake.
    assert inspect.getcoroutinestate(work) == inspect.CORO_CLOSED


async def leave() -> None:
    """Ends the program from a task of its own, as a handler may do."""
    raise SystemExit(3)


def test_leaving_the_program_in_a_task_still_ends_the_bot_completely() -> None:
    app = bot.Bot(bot_room.TOKEN)
    notes: list[str] = []
    tasks: list[asyncio.Task[None]] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        tasks.append(asyncio.create_task(leave()))
        try:
            await fake_discord.until(tasks[0].done)
            await fake_discord.until(lambda: False)
        except asyncio.CancelledError:
            notes.append("stops")
            raise

    with pytest.raises(SystemExit) as info:
        app.run(prepare)

    assert info.value.code == 3
    assert notes == ["first loads", "stops", "first unloads"]
    # Nobody else asks for it. Without this, Python would complain much
    # later, in the log of another test.
    assert isinstance(tasks[0].exception(), SystemExit)


async def cancel_all() -> None:
    """Ends everything, as old examples for asyncio do."""
    for task in asyncio.all_tasks():
        task.cancel()


def test_a_program_may_end_the_bot_by_cancelling_every_task() -> None:
    app = bot.Bot(bot_room.TOKEN)
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        for _ in range(2):  # The second time, the bot ends already.
            tasks.append(asyncio.create_task(cancel_all()))
            with contextlib.suppress(asyncio.CancelledError):
                await fake_discord.until(lambda: False)
        raise asyncio.CancelledError

    tasks: list[asyncio.Task[None]] = []
    app.run(prepare)  # It raises nothing.

    assert len(tasks) == 2
    assert app.plugins.loaded == {}
