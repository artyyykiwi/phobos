"""Old messages can be read from both ends, one page at a time."""

from collections.abc import AsyncIterator
import datetime

import pytest

from fake_discord import rest as fake_rest
from phobos import models
from phobos import restful

NOON = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.UTC)
SECOND = datetime.timedelta(seconds=1)


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


def pages(discord: fake_rest.FakeREST) -> list[dict[str, str]]:
    """Returns what each call asked for, and forgets the calls."""
    asked = [call.query for call in discord.calls]
    discord.calls.clear()
    return asked


async def read(messages) -> list[int]:
    return [int(message.id) async for message in messages]


async def test_before_goes_back_from_there(discord, rest) -> None:
    discord.fill(5, 250, ids=range(1, 251))

    assert await read(rest.history(5, before=151)) == [*range(150, 0, -1)]

    assert pages(discord) == [
        {"limit": "100", "before": "151"},
        {"limit": "100", "before": "51"},
    ]


async def test_after_goes_from_the_oldest_to_the_newest(discord, rest) -> None:
    discord.fill(5, 250, ids=range(1, 251))

    assert await read(rest.history(5, after=100)) == [*range(101, 251)]

    assert pages(discord) == [
        {"limit": "100", "after": "100"},
        {"limit": "100", "after": "200"},
    ]


async def test_both_together_read_what_lies_between(discord, rest) -> None:
    discord.fill(5, 500, ids=range(1, 501))

    # The oldest comes first here too.
    found = await read(rest.history(5, after=100, before=251))

    assert found == [*range(101, 251)]
    # Discord does not take both, so the client must see the end itself.
    assert pages(discord) == [
        {"limit": "100", "after": "100"},
        {"limit": "100", "after": "200"},
    ]


@pytest.mark.parametrize(
    ("after", "before", "calls"),
    [
        (100, 202, 2),  # Something may follow after the full page.
        (100, 201, 1),  # No ID fits between 200 and 201.
        (100, 150, 1),
        (100, 102, 1),
        (100, 101, 0),
        (100, 100, 0),
        (100, 50, 0),
        (400, 9000, 1),
        (500, 9000, 1),
    ],
)
async def test_between_two_ids_no_page_is_too_many(
    discord, rest, after, before, calls
) -> None:
    discord.fill(5, 450, ids=range(1, 451))

    found = await read(rest.history(5, after=after, before=before))

    assert found == [*range(after + 1, min(before, 451))]
    assert len(pages(discord)) == calls


async def test_a_page_that_passes_the_end_is_the_last(discord, rest) -> None:
    # Real IDs have gaps, so the last one never touches the end.
    discord.fill(5, 450, ids=range(10, 4510, 10))

    found = await read(rest.history(5, after=1000, before=1505))

    assert found == [*range(1010, 1510, 10)]
    assert len(pages(discord)) == 1


async def test_a_loop_that_stops_asks_for_nothing_more(discord, rest) -> None:
    discord.fill(5, 500, ids=range(1, 501))

    for ends in ({"after": 100}, {"after": 100, "before": 400}):
        async for message in rest.history(5, **ends):
            if message.id == 200:  # The last one of the first page.
                break
        assert len(pages(discord)) == 1


@pytest.mark.parametrize(
    ("most", "sizes"), [(0, []), (30, [30]), (100, [100]), (150, [100, 50])]
)
async def test_forwards_it_asks_only_for_what_it_returns(
    discord, rest, most, sizes
) -> None:
    discord.fill(5, 500, ids=range(1, 501))

    for ends in ({"after": 100}, {"after": 100, "before": 400}):
        found = await read(rest.history(5, **ends, most=most))
        assert found == [*range(101, 101 + most)]
        assert [int(one["limit"]) for one in pages(discord)] == sizes


async def test_a_time_works_like_an_id(discord, rest) -> None:
    first = models.Snowflake.from_time(NOON)
    # Two messages for each second. Both have the same time.
    ids = [first + (n // 2 * 1000 << 22) + n % 2 for n in range(20)]
    discord.fill(5, 20, ids=ids)

    until = [
        message async for message in rest.history(5, before=NOON + 3 * SECOND)
    ]
    since = [
        message async for message in rest.history(5, after=NOON + 3 * SECOND)
    ]
    between = rest.history(5, after=NOON + SECOND, before=NOON + 2 * SECOND)

    # Together they have each message, and none of them twice.
    assert [message.id for message in until] == ids[5::-1]
    assert [message.id for message in since] == ids[6:]
    assert max(one.id.created_at for one in until) < NOON + 3 * SECOND
    assert min(one.id.created_at for one in since) == NOON + 3 * SECOND
    assert await read(between) == ids[2:4]


async def test_a_time_from_before_discord_means_the_start(
    discord, rest
) -> None:
    discord.fill(5, 3)
    long_ago = datetime.datetime(1999, 1, 1, tzinfo=datetime.UTC)

    assert len(await read(rest.history(5, after=long_ago))) == 3
    assert await read(rest.history(5, before=long_ago)) == []


async def test_a_time_without_a_zone_raises_at_once(discord, rest) -> None:
    for end in ("before", "after"):
        with pytest.raises(ValueError, match="no time zone"):
            rest.history(5, **{end: datetime.datetime(2026, 12, 26)})
    assert discord.calls == []


async def test_the_neighbours_of_a_message_come_with_it(discord, rest) -> None:
    discord.fill(5, 90, ids=range(1, 91))

    few = await rest.messages_around(5, 40, most=5)
    many = await rest.messages_around(5, 40)

    assert [message.id for message in few] == [42, 41, 40, 39, 38]
    assert all(isinstance(message, models.Message) for message in few)
    assert len(many) == 50
    assert pages(discord) == [
        {"around": "40", "limit": "5"},
        {"around": "40", "limit": "50"},
    ]


@pytest.mark.parametrize("most", [0, -1, 101])
async def test_too_many_neighbours_raise_before_the_call(
    discord, rest, most
) -> None:
    with pytest.raises(ValueError, match="from 1 to 100"):
        await rest.messages_around(5, 40, most=most)
    assert discord.calls == []
