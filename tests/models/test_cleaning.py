"""Deleting many messages: all that should go, and nothing else."""

from collections.abc import AsyncIterator
import datetime

import pytest

from fake_discord import rest as fake_rest
from fake_discord import waiting
from phobos import errors
from phobos import models
from phobos import restful

CHANNEL = 5
HOUR = 1 / 24


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        server.add_channel(CHANNEL)
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
async def channel(rest) -> models.Channel:
    return await rest.get_channel(CHANNEL)


def fill(discord, *days: float) -> list[int]:
    """Puts messages into the channel that are so many days old."""
    ids = [
        waiting.make_id(days=age) + number for number, age in enumerate(days)
    ]
    discord.fill(CHANNEL, len(ids), ids=ids)
    return ids


def make(message_id: int) -> models.Message:
    """Makes one of these messages, as an event would bring it."""
    return models.Message(
        id=models.Snowflake(message_id),
        channel_id=models.Snowflake(CHANNEL),
        author=models.User(id=models.Snowflake(7), username="ada"),
    )


def left(discord) -> list[int]:
    """Returns what is still in the channel."""
    return [int(message["id"]) for message in discord.channels[CHANNEL]]


def deletions(discord) -> list[tuple[str, int]]:
    """Returns how each call deleted messages, and how many."""
    return [
        (call.method, len(call.json["messages"]) if call.json else 1)
        for call in discord.calls
        if call.method == "DELETE" or call.path.endswith("bulk-delete")
    ]


# delete_messages takes any number.


@pytest.mark.parametrize(
    ("count", "calls"),
    [
        (0, []),
        (1, [("DELETE", 1)]),
        (2, [("POST", 2)]),
        (100, [("POST", 100)]),
        (101, [("POST", 100), ("DELETE", 1)]),
        (250, [("POST", 100), ("POST", 100), ("POST", 50)]),
    ],
)
async def test_any_number_of_messages_goes_in_few_calls(
    count, calls, discord, channel
) -> None:
    kept, *ids = fill(discord, *[1.0] * (count + 1))

    await channel.delete_messages(ids)

    assert left(discord) == [kept]
    assert deletions(discord) == calls


async def test_the_same_message_twice_is_one(discord, channel) -> None:
    first, second = fill(discord, 2, 1)

    await channel.delete_messages([first, second, make(second), first])

    assert left(discord) == []
    assert deletions(discord) == [("POST", 2)]


async def test_a_message_that_is_gone_does_no_harm(discord, channel) -> None:
    (last,) = fill(discord, 1)

    await channel.delete_messages([last - 1])
    await channel.delete_messages([last - 1, last])

    assert left(discord) == []


async def test_another_error_for_one_message_is_not_hidden(
    discord, channel
) -> None:
    (only,) = fill(discord, 1)
    discord.refuse_next(404, 10003, "Unknown Channel")

    with pytest.raises(errors.NotFoundError, match="Unknown Channel"):
        await channel.delete_messages([only])


async def test_one_that_is_too_old_keeps_all_the_others(
    discord, channel
) -> None:
    ids = fill(discord, 15, *[1.0] * 150)

    # The newest is first here, and Discord must still see the old one
    # before anything is gone.
    with pytest.raises(errors.HTTPError, match="one by one"):
        await channel.delete_messages(ids[::-1])

    assert left(discord) == ids


async def test_the_reason_goes_along_where_discord_takes_it(
    discord, channel
) -> None:
    await channel.delete_messages(fill(discord, 2, 1), reason="spam")
    await channel.delete_messages(fill(discord, 1), reason="spam")

    _, many, one = discord.calls
    assert many.headers["X-Audit-Log-Reason"] == "spam"
    assert "X-Audit-Log-Reason" not in one.headers


# purge looks first.


async def test_purge_deletes_the_newest_and_returns_them(
    discord, channel
) -> None:
    oldest, *ids = fill(discord, 5, 4, 3, 2)

    gone = await channel.purge(3, reason="tidy")

    assert left(discord) == [oldest]
    assert [message.id for message in gone] == ids[::-1]
    assert [message.content for message in gone] == ["4", "3", "2"]
    assert discord.calls[-1].headers["X-Audit-Log-Reason"] == "tidy"


async def test_check_decides_which_ones_go(discord, channel) -> None:
    ids = fill(discord, *[1.0] * 150)

    gone = await channel.purge(
        120, check=lambda message: int(message.content) % 2 == 0
    )

    # It has looked at the newest 120, and only half of them are even.
    assert len(gone) == 60
    assert left(discord) == [
        one for number, one in enumerate(ids, 1) if number <= 30 or number % 2
    ]


@pytest.mark.parametrize("count", [0, 1, 100, 101])
async def test_a_channel_can_be_empty_or_have_one_too_many(
    count, discord, channel
) -> None:
    fill(discord, *[1.0] * count)

    assert len(await channel.purge(500)) == count

    assert left(discord) == []


async def test_an_error_in_check_deletes_nothing(discord, channel) -> None:
    ids = fill(discord, *[1.0] * 150)

    def check(message: models.Message) -> bool:
        return 1 / (int(message.content) - 10) > 0

    with pytest.raises(ZeroDivisionError):
        await channel.purge(150, check=check)

    assert left(discord) == ids


async def test_an_async_check_deletes_nothing(discord, channel) -> None:
    ids = fill(discord, 2, 1)

    async def check(message: models.Message) -> bool:
        return False

    # What it returns would count as yes for every message.
    with pytest.raises(ValueError, match="without `async`"):
        await channel.purge(10, check=check)

    assert left(discord) == ids


async def test_old_messages_stay_and_stop_the_search(discord, channel) -> None:
    ids = fill(discord, *[20.0] * 250, 15, 13, 1)

    gone = await channel.purge(1000)

    assert left(discord) == ids[:-2]
    assert len(gone) == 2
    # It does not read on when all that follows is too old.
    assert len([c for c in discord.calls if c.method == "GET"]) == 2


async def test_clocks_that_differ_a_little_do_no_harm(
    discord, channel
) -> None:
    nearly, _, _ = fill(discord, 14 - HOUR / 2, 14 - 2 * HOUR, 1)

    await channel.purge(10)

    # Discord could already find the first one too old.
    assert left(discord) == [nearly]


async def test_after_begins_with_the_oldest(discord, channel) -> None:
    ids = fill(discord, 6, 5, 4, 3, 2)

    gone = await channel.purge(2, after=ids[0])

    assert [message.id for message in gone] == ids[1:3]
    assert left(discord) == [ids[0], *ids[3:]]


async def test_after_can_lie_before_the_two_weeks(discord, channel) -> None:
    ids = fill(discord, *[30.0] * 120, 3, 2, 1)
    long_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(40)

    # Neither may fill `most` with messages that are too old.
    first = await channel.purge(1, after=ids[0])
    second = await channel.purge(1, after=long_ago)

    assert [message.id for message in first + second] == ids[-3:-1]


async def test_a_time_or_a_message_can_be_the_end(discord, channel) -> None:
    ids = fill(discord, 6, 5, 4, 3, 2, 1)
    now = datetime.datetime.now(datetime.UTC)

    await channel.purge(
        10,
        after=now - datetime.timedelta(days=4.5),
        before=make(ids[-1]),
    )
    assert left(discord) == [*ids[:2], ids[-1]]

    await channel.purge(1, before=now - datetime.timedelta(days=5.5))
    assert left(discord) == [ids[1], ids[-1]]


async def test_a_time_without_a_zone_deletes_nothing(discord, channel) -> None:
    ids = fill(discord, 2, 1)
    naive = datetime.datetime(2026, 12, 1)

    for option in ("before", "after"):
        with pytest.raises(ValueError, match="time zone"):
            await channel.purge(10, **{option: naive})

    assert left(discord) == ids


async def test_pinned_messages_stay(discord, channel) -> None:
    pinned, _ = fill(discord, 2, 1)
    discord.channels[CHANNEL][0]["pinned"] = True

    await channel.purge(10, check=lambda message: True)

    assert left(discord) == [pinned]


async def test_what_nobody_can_delete_stays(discord, channel) -> None:
    starter, _, joined, _ = fill(discord, 4, 3, 2, 1)
    discord.channels[CHANNEL][0]["type"] = 21
    discord.channels[CHANNEL][2]["type"] = 1
    # The welcome of a new member can go.
    discord.channels[CHANNEL][3]["type"] = 7

    await channel.purge(10)

    assert left(discord) == [starter, joined]


@pytest.mark.parametrize("most", [None, "10", 2.5, -1])
async def test_purge_wants_a_number_of_messages(
    most, discord, channel
) -> None:
    ids = fill(discord, 1)
    before = len(discord.calls)

    with pytest.raises(ValueError, match="number of messages"):
        await channel.purge(most)

    assert left(discord) == ids
    assert len(discord.calls) == before


async def test_zero_messages_are_none(discord, channel) -> None:
    ids = fill(discord, 1)

    assert await channel.purge(0) == []

    assert left(discord) == ids
