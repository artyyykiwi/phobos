"""People see that the bot is typing, as long as it works."""

import asyncio
import functools

import pytest

from fake_discord import waiting
from phobos import errors
from phobos import events
from phobos import models
from phobos.models.channels import typing_signs


def quickly(test):
    """Runs a test with a clock that jumps instead of waiting."""

    @functools.wraps(test)
    def run(**given: object) -> None:
        with asyncio.Runner(loop_factory=waiting.JumpingLoop) as runner:
            runner.run(asyncio.wait_for(test(**given), 10_000))

    return run


CHANNEL = models.Channel(id=models.Snowflake(5))
MESSAGE = models.Message(
    id=models.Snowflake(6),
    channel_id=models.Snowflake(5),
    author=models.User(id=models.Snowflake(7), username="ada"),
)


@pytest.fixture(params=[CHANNEL, MESSAGE], ids=["channel", "message"])
def place(request, client):
    """Both know where to type."""
    return models.connect(request.param, client)


def signs(client) -> int:
    assert {call[:2] for call in client.calls} <= {("show_typing", (5,))}
    return len(client.calls)


@quickly
async def test_the_sign_is_there_at_once_and_again(place, client) -> None:
    async with place.typing():
        await asyncio.sleep(0.1)
        assert signs(client) == 1
        # Discord hides it after ten seconds.
        await asyncio.sleep(29)
        assert signs(client) == 4

    await asyncio.sleep(60)
    assert signs(client) == 4


@quickly
async def test_it_ends_with_the_work(place, client) -> None:
    before = asyncio.all_tasks()

    async with place.typing():
        await asyncio.sleep(0.1)
        assert len(asyncio.all_tasks()) == len(before) + 1

    assert asyncio.all_tasks() == before


@quickly
async def test_a_call_that_hangs_does_not_hold_up_the_end(
    place, client
) -> None:
    calling = asyncio.Event()

    async def hang(channel_id: int) -> None:
        calling.set()
        await asyncio.Event().wait()

    client.show_typing = hang

    async with asyncio.timeout(5):
        async with place.typing():
            await calling.wait()


@quickly
async def test_an_error_in_the_work_comes_out(place, client) -> None:
    with pytest.raises(ZeroDivisionError):
        async with place.typing():
            raise ZeroDivisionError


@quickly
async def test_an_error_of_the_sign_is_only_a_line_in_the_log(
    place, client, caplog
) -> None:
    def fail(name: str) -> None:
        raise errors.UnreachableError("no network")

    client.answer = fail

    async with place.typing():
        await asyncio.sleep(30)

    # It does not try again and again.
    assert signs(client) == 1
    (line,) = caplog.records
    assert line.levelname == "WARNING"
    assert line.name == typing_signs.__name__
    assert "no network" in line.getMessage()


@quickly
async def test_the_work_can_be_cancelled(place, client) -> None:
    async def work() -> None:
        async with place.typing():
            await asyncio.sleep(3600)

    before = asyncio.all_tasks()
    working = asyncio.create_task(work())
    await asyncio.sleep(1)

    working.cancel()
    await asyncio.wait([working])

    assert working.cancelled()
    assert asyncio.all_tasks() == before


@quickly
async def test_two_at_the_same_time_do_not_disturb_each_other(
    place, client
) -> None:
    async with place.typing():
        async with place.typing():
            await asyncio.sleep(1)
        await asyncio.sleep(8)

    assert signs(client) == 3


@quickly
async def test_without_a_client_it_fails_before_the_work() -> None:
    with pytest.raises(errors.NotConnectedError, match=r"Channel\.typing"):
        CHANNEL.typing()


@quickly
async def test_a_listener_can_type_in_the_channel_of_an_event(
    client, read
) -> None:
    event = read(
        "MESSAGE_CREATE",
        {
            "id": "6",
            "channel_id": "5",
            "author": {"id": "7", "username": "ada"},
        },
    )
    assert isinstance(event, events.MessageCreate)

    async with event.typing():
        await asyncio.sleep(1)

    assert signs(client) == 1
