"""A bot looks how often it may still start, before it does."""

import asyncio

import pytest

from bot import bot_room
import fake_discord
from phobos import errors
from phobos import intents
from phobos import sharding


def make_sharded(room, count: int):
    """Returns a bot with several connections to Discord."""
    many = sharding.ShardedGateway(
        room.discord.token,
        intents=intents.UNPRIVILEGED,
        count=count,
        max_concurrency=count,
        url=room.discord.url,
    )
    return room.make_bot(gateway_client=many)


def told(caplog) -> list[str]:
    """Returns what the bot says about its sessions."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "phobos.bot.limits"
    ]


@pytest.mark.parametrize("left", [0, 1, 10])
async def test_a_bot_does_not_use_up_its_last_sessions(room, left) -> None:
    room.api.sessions_left = left
    app = room.make_bot()

    @app.command()
    async def ping(context) -> None:
        """Say hello."""

    with pytest.raises(errors.StartError) as caught:
        await app.start()

    text = str(caught.value)
    assert f"{left} of 1000" in text
    assert "resets its token" in text
    assert "in about 4 hours" in text
    assert room.discord.connections == []
    assert room.uploads() == []  # A crash that repeats uploads nothing.


async def test_one_more_than_that_is_enough(room, caplog) -> None:
    room.api.sessions_left = 11
    async with room.running(room.make_bot()):
        pass
    [warning] = told(caplog)
    assert "11 of 1000" in warning


@pytest.mark.parametrize(("left", "can_start"), [(12, False), (13, True)])
async def test_every_shard_needs_a_session(room, left, can_start) -> None:
    room.api.sessions_left = left
    app = make_sharded(room, 3)
    if can_start:
        async with room.running(app):
            await fake_discord.until(lambda: len(room.discord.sessions) == 3)
    else:
        with pytest.raises(errors.StartError, match="needs 3 more"):
            await app.start()
        assert room.discord.connections == []


@pytest.mark.parametrize(("left", "is_told"), [(201, False), (200, True)])
async def test_the_log_warns_before_it_is_too_late(
    room, caplog, left, is_told
) -> None:
    room.api.sessions_left = left
    async with room.running(room.make_bot()):
        pass
    assert bool(told(caplog)) == is_told


async def test_a_bot_that_may_not_start_still_cleans_up(room) -> None:
    room.api.sessions_left = 0
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("clock", notes))

    with pytest.raises(errors.StartError):
        await app.start(prepare)
    assert notes == ["clock loads", "clock unloads"]


# Discord does not always answer. That must not keep a bot away.


async def test_a_bot_starts_if_nobody_knows_the_number(room, caplog) -> None:
    room.api.sessions_left = None
    async with room.running(room.make_bot()):
        pass
    assert told(caplog) == []


@pytest.mark.parametrize(
    "answer",
    [{}, {"url": "wss://gateway.discord.gg"}, b"no json"],
    ids=["empty", "only the address", "unreadable"],
)
async def test_a_strange_answer_keeps_no_bot_away(room, answer) -> None:
    room.api.reply_next(answer)
    async with room.running(room.make_bot()):
        pass


async def test_a_refusal_keeps_no_bot_away(room, caplog) -> None:
    caplog.set_level("INFO")
    room.api.refuse_next(403, 0, "Not today")
    async with room.running(room.make_bot()):
        pass
    [line] = told(caplog)
    assert "how often" in line


async def test_a_slow_answer_keeps_no_bot_away(
    room, monkeypatch, caplog
) -> None:
    caplog.set_level("INFO")
    monkeypatch.setattr("phobos.bot.limits._SECONDS", 0.05)
    room.api.lag_next(1)
    async with asyncio.timeout(0.9):
        async with room.running(room.make_bot()):
            pass
    assert "took too long" in caplog.text


async def test_a_bot_can_stop_while_it_asks(room) -> None:
    room.api.lag_next(1)
    app = room.make_bot()
    task = asyncio.create_task(app.start())
    await fake_discord.until(lambda: not room.api.accidents)
    app.stop()
    async with asyncio.timeout(0.9):
        await task
    assert room.discord.connections == []
