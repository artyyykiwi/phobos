"""The bot always ends completely, and in the right order."""

import asyncio
import contextlib
import gc
import logging
import weakref

import pytest

from bot import bot_room
import fake_discord
from phobos import errors
from phobos import events
from phobos import tasks
from phobos.bot import timers


async def test_the_end_goes_through_every_part_in_order(room, caplog) -> None:
    app = room.make_bot()
    notes: list[str] = []
    can_end = asyncio.Event()

    @app.listen()
    async def slow(event: events.MessageCreate) -> None:
        notes.append(f"heard {event.content}")
        await can_end.wait()
        await asyncio.sleep(0.05)  # Slower than closing everything.
        assert room.discord.connection.close_code is None
        await app.rest.send_message(event.channel_id, "done")
        notes.append("handler ends")

    class Last(bot_room.Noted):
        """It unloads last, and sends events while the bot ends."""

        async def on_load(self, scope) -> None:
            await super().on_load(scope)
            await scope.enter(self._send_one_more())

        @contextlib.asynccontextmanager
        async def _send_one_more(self):
            yield
            await room.discord.send("MESSAGE_CREATE", ada.write("too late"))
            assert room.discord.connection.close_code is None
            can_end.set()

    async def prepare() -> None:
        await app.plugins.load(Last("first", notes))
        await app.plugins.load(bot_room.Noted("second", notes))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare):
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await fake_discord.until(lambda: "heard hello" in notes)

    assert notes == [
        "first loads",
        "second loads",
        "heard hello",
        "second unloads",
        "first unloads",
        "handler ends",
    ]
    assert room.said() == ["hello", "too late", "done"]
    assert room.discord.connection.close_code == 1000
    with pytest.raises(errors.NotConnectedError):
        await app.rest.send_message(5, "after the end")
    assert "ERROR" not in caplog.text


async def test_an_error_while_preparing_still_ends_everything(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        raise LookupError("no database")

    with pytest.raises(LookupError, match="no database"):
        await app.start(prepare)

    assert notes == ["first loads", "first unloads"]
    assert room.discord.connections == []
    with pytest.raises(errors.NotConnectedError):
        await app.rest.send_message(5, "after the end")


@pytest.mark.parametrize(
    ("code", "words"),
    [(4004, "token is wrong"), (4014, "4014")],
    ids=["wrong token", "forbidden intent"],
)
async def test_a_refusal_ends_everything_and_says_what_to_do(
    room, caplog, code, words
) -> None:
    room.discord.refusal = code
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(errors.GatewayClosedError, match=words) as info,
    ):
        async with asyncio.timeout(5):
            await app.start(prepare)

    assert info.value.code == code
    assert notes == ["first loads", "first unloads"]
    assert bot_room.TOKEN not in caplog.text + str(info.value)
    with pytest.raises(errors.NotConnectedError):
        await app.rest.send_message(5, "after the end")


async def test_a_final_code_later_ends_everything_too(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))

    with pytest.raises(errors.GatewayClosedError):
        async with room.running(app, prepare) as task:
            await room.discord.connection.close(4014)
            await asyncio.wait([task], timeout=5)
            task.result()

    assert notes == ["first loads", "first unloads"]


async def test_a_step_that_fails_does_not_stop_the_others(
    room, caplog
) -> None:
    app = room.make_bot()
    notes: list[str] = []

    class Broken(bot_room.Noted):
        @contextlib.asynccontextmanager
        async def _note_the_end(self):
            yield
            raise RuntimeError("cannot close")

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        await app.plugins.load(Broken("broken", notes))

    async with room.running(app, prepare):
        pass

    assert notes[-1] == "first unloads"
    assert "cannot close" in caplog.text
    assert room.discord.connection.close_code == 1000


async def test_a_second_cancel_ends_only_what_is_slow(room) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))
        await app.plugins.load(bot_room.Noted("slow", notes, slow=60))

    async with room.running(app, prepare) as task:
        task.cancel()
        await fake_discord.until(lambda: "slow unloads" in notes)
        task.cancel()
        await asyncio.wait([task], timeout=5)
        assert task.cancelled()

    assert notes[-1] == "first unloads"
    assert room.discord.connection.close_code == 1000


async def test_timers_stop_and_clean_up_before_the_bot_goes_offline(
    room,
) -> None:
    app = room.make_bot()
    notes = []

    @app.every(bot_room.SOON)
    async def tick() -> None:
        notes.append("runs")
        try:
            await asyncio.sleep(60)
        finally:
            await asyncio.sleep(0.05)  # Slower than closing everything.
            notes.append(room.discord.connection.close_code)

    async with room.running(app):
        await fake_discord.until(lambda: notes)

    assert notes == ["runs", None]


async def test_a_timer_that_never_ends_does_not_hold_up_the_others(
    room, caplog, monkeypatch
) -> None:
    monkeypatch.setattr(timers, "_PATIENCE", 0.05)
    app = room.make_bot()
    can_end = asyncio.Event()
    notes = []

    @app.every(bot_room.SOON)
    async def stubborn() -> None:
        notes.append("runs")
        while not can_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await can_end.wait()
        notes.append("ends")

    @app.every(bot_room.SOON)
    async def calm() -> None: ...

    async with room.running(app):
        await fake_discord.until(lambda: notes)

    assert "The timer stubborn was stopped, but it still runs" in caplog.text
    assert "calm" not in caplog.text
    assert room.discord.connection.close_code == 1000
    can_end.set()
    await fake_discord.until(lambda: notes == ["runs", "ends"])


async def test_a_timer_starts_at_once_in_a_running_bot_and_can_go_again(
    room,
) -> None:
    app = room.make_bot()
    ticks = []

    async def tick() -> None:
        ticks.append(1)

    async with room.running(app):
        remove = app.add_timer(tasks.Timer(tasks.Every(bot_room.SOON), tick))
        await fake_discord.until(lambda: ticks)
        remove()
        remove()  # Nothing happens.
        ticks.clear()
        await asyncio.sleep(0.05)

    assert ticks == []


def write_slowly(app, notes: list[str]) -> tasks.Timer:
    """Returns a timer that needs the REST client when it is stopped."""

    async def write() -> None:
        notes.append("writes")
        try:
            await asyncio.Event().wait()
        finally:
            notes.append("saves")
            await asyncio.sleep(0.05)  # Slower than closing everything.
            await app.rest.send_message(5, "saved")

    return tasks.Timer(tasks.Every(bot_room.SOON), write)


async def test_a_timer_that_takes_itself_away_does_not_hide_the_next_one(
    room,
) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def leave() -> None:
        notes.append("leaves")
        try:
            await asyncio.Event().wait()
        finally:
            remove()

    remove = app.add_timer(tasks.Timer(tasks.Every(bot_room.SOON), leave))
    app.add_timer(write_slowly(app, notes))
    async with room.running(app):
        await fake_discord.until(lambda: {"leaves", "writes"} <= {*notes})

    assert room.said() == ["saved"]


async def test_the_end_waits_for_a_timer_that_was_just_taken_away(
    room, caplog
) -> None:
    app = room.make_bot()
    notes: list[str] = []
    remove = app.add_timer(write_slowly(app, notes))
    async with room.running(app):
        await fake_discord.until(lambda: "writes" in notes)
        remove()
        del remove  # Nobody else knows the timer now.
        await fake_discord.until(lambda: "saves" in notes)
        gc.collect()

    assert room.said() == ["saved"]
    assert "ERROR" not in caplog.text


async def test_a_bot_forgets_the_timers_that_were_taken_away(room) -> None:
    app = room.make_bot()
    ticks = []

    async def tick() -> None:
        ticks.append(1)

    async with room.running(app):
        timer = tasks.Timer(tasks.Every(bot_room.SOON), tick)
        gone = weakref.ref(timer)
        remove = app.add_timer(timer)
        await fake_discord.until(lambda: ticks)
        remove()
        del timer, remove

        def is_gone() -> bool:
            gc.collect()
            return gone() is None

        await fake_discord.until(is_gone)


async def test_the_end_leaves_a_timer_alone_that_runs_somewhere_else(
    room, caplog
) -> None:
    app = room.make_bot()
    ticks = []

    async def tick() -> None:
        ticks.append(1)

    timer = tasks.Timer(tasks.Every(bot_room.SOON), tick)
    async with room.running(app):
        remove = app.add_timer(timer)
        await fake_discord.until(lambda: ticks)
        remove()
        timer.start()

    assert "ERROR" not in caplog.text  # Nobody has waited for it.
    ticks.clear()
    await fake_discord.until(lambda: ticks)
    timer.stop()
    await timer.wait()
