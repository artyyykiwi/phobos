"""How the line to Discord is, and in which servers the bot is new."""

import asyncio
from collections.abc import AsyncIterator
import functools
import math

import pytest

import fake_discord
from models import recorder
from phobos import cache
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import sharding
from phobos.gateway import limits

Opcode = fake_discord.Opcode


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeGateway]:
    async with fake_discord.FakeGateway() as fake:
        yield fake


@pytest.fixture(autouse=True)
def quick_return(monkeypatch) -> None:
    """Shortens the waits that grow, to be fast."""
    quick = functools.partial(limits.Backoff, first=0.05)
    monkeypatch.setattr(limits, "Backoff", quick)
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 0.2)


def connect(discord, **more) -> gateway.GatewayClient:
    return gateway.GatewayClient(
        discord.token, intents=intents.Intents.GUILDS, url=discord.url, **more
    )


async def test_the_client_knows_whether_it_is_connected(discord) -> None:
    client = connect(discord)
    assert not client.is_connected
    async with asyncio.timeout(5), client:
        assert not client.is_connected
        await anext(client)
        assert client.is_connected

        discord.is_silent = True
        await discord.connection.close(4000)
        await fake_discord.until(lambda: len(discord.connections) == 2)
        # The new line is there, but Discord has not accepted it.
        assert not client.is_connected
        discord.is_silent = False
        discord.connection.drop()
        await fake_discord.until(lambda: client.is_connected)
    assert not client.is_connected


async def test_a_line_that_closes_is_not_connected_any_more(
    discord, monkeypatch
) -> None:
    # Discord does not answer the goodbye, so it takes some time.
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 1.0)
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        discord.connection.stop_reading()
        await discord.connection.send(Opcode.RECONNECT)
        async with asyncio.timeout(0.5):
            await fake_discord.until(lambda: not client.is_connected)
        assert len(discord.connections) == 1
        assert math.isnan(client.latency)


async def test_a_refusal_for_good_is_no_connection(discord) -> None:
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.close(4004)
        await fake_discord.until(lambda: not client.is_connected)
        with pytest.raises(errors.GatewayClosedError):
            await anext(client)
        assert not client.is_connected


async def test_the_latency_is_what_a_heartbeat_takes(discord) -> None:
    client = connect(discord)
    assert math.isnan(client.latency)
    discord.answers_heartbeats = False
    async with asyncio.timeout(5), client:
        await anext(client)
        assert math.isnan(client.latency)  # Nobody has measured yet.

        # An answer without a question tells nothing.
        await discord.connection.send(Opcode.HEARTBEAT_ACK)
        await discord.connection.send(Opcode.HEARTBEAT)
        beats = functools.partial(
            discord.connection.payloads, Opcode.HEARTBEAT
        )
        await fake_discord.until(beats)
        assert math.isnan(client.latency)

        clock = asyncio.get_running_loop()
        before = clock.time()
        await asyncio.sleep(0.05)
        waited = clock.time() - before
        await discord.connection.send(Opcode.HEARTBEAT_ACK)
        await fake_discord.until(lambda: not math.isnan(client.latency))
        assert waited <= client.latency + 2 * fake_discord.TICK
        assert client.latency < 2

        # The next one is measured from its own start.
        old = client.latency
        await asyncio.sleep(0.1)
        await discord.connection.send(Opcode.HEARTBEAT)
        await fake_discord.until(lambda: len(beats()) == 2)
        await discord.connection.send(Opcode.HEARTBEAT_ACK)
        await fake_discord.until(lambda: client.latency != old)
        assert client.latency < 0.1

        # It says nothing about the next line.
        await discord.connection.close(4000)
        await fake_discord.until(
            lambda: len(discord.connections) == 2 and client.is_connected
        )
        assert math.isnan(client.latency)
    assert math.isnan(client.latency)


async def test_two_questions_at_once_are_measured_from_the_first(
    discord,
) -> None:
    discord.answers_heartbeats = False
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        line = discord.connection
        await line.send(Opcode.HEARTBEAT)
        await fake_discord.until(lambda: line.payloads(Opcode.HEARTBEAT))
        await asyncio.sleep(0.05)
        await line.send(Opcode.HEARTBEAT)
        await fake_discord.until(
            lambda: len(line.payloads(Opcode.HEARTBEAT)) == 2
        )
        await line.send(Opcode.HEARTBEAT_ACK)
        await fake_discord.until(lambda: not math.isnan(client.latency))
        assert client.latency >= 0.05 - 2 * fake_discord.TICK


async def test_many_shards_speak_with_one_voice(discord) -> None:
    many = sharding.ShardedGateway(
        discord.token,
        count=2,
        max_concurrency=2,
        intents=intents.Intents.GUILDS,
        url=discord.url,
    )
    assert not many.is_connected
    assert math.isnan(many.latency)
    discord.answers_heartbeats = False
    async with asyncio.timeout(5), many:
        await anext(many)
        await anext(many)
        assert many.is_connected
        assert math.isnan(many.latency)

        lines = [discord.find_session(each).connection for each in (0, 1)]
        for number, line in enumerate(lines):
            await line.send(Opcode.HEARTBEAT)
            await fake_discord.until(
                functools.partial(line.payloads, Opcode.HEARTBEAT)
            )
            await asyncio.sleep(0.1 * number)
            await line.send(Opcode.HEARTBEAT_ACK)
            await fake_discord.until(lambda: not math.isnan(many.latency))
            if number == 0:
                # Only one knows it, and the other does not disturb.
                first = many.latency
        await fake_discord.until(lambda: many.latency != first)
        # The average, so half of what the slow one needs.
        assert many.latency >= 0.05 - 2 * fake_discord.TICK
        assert first < many.latency

        discord.is_silent = True
        lines[1].drop()
        await fake_discord.until(lambda: not many.is_connected)
        assert many.latency == pytest.approx(first)


# New servers


def server(number: int, **more: object) -> dict[str, object]:
    return {"id": str(number), "name": f"Server {number}", **more}


async def next_server(client) -> events.GuildCreate:
    async for event in client:
        if isinstance(event, events.GuildCreate):
            return event
    raise AssertionError


async def test_only_a_server_that_was_not_there_is_new(discord) -> None:
    discord.ready = {"guilds": [{"id": "1", "unavailable": True}]}
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("GUILD_CREATE", server(1))
        assert not (await next_server(client)).is_new

        await discord.send("GUILD_CREATE", server(2, name="Hall"))
        event = await next_server(client)
        assert event.is_new
        assert event.name == "Hall"

        # An outage ends.
        for number in (1, 2):
            await discord.send(
                "GUILD_DELETE", {"id": str(number), "unavailable": True}
            )
            await discord.send("GUILD_CREATE", server(number))
            assert not (await next_server(client)).is_new

        # Somebody removes the bot, and adds it again.
        await discord.send("GUILD_DELETE", {"id": "1"})
        await discord.send("GUILD_CREATE", server(1))
        assert (await next_server(client)).is_new


async def test_a_new_server_in_an_outage_is_new_when_it_is_back(
    discord,
) -> None:
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("GUILD_CREATE", server(1, unavailable=True))
        assert not (await next_server(client)).is_new
        await discord.send("GUILD_CREATE", server(1))
        assert (await next_server(client)).is_new


async def test_a_new_session_does_not_make_old_servers_new(discord) -> None:
    discord.ready = {"guilds": [{"id": "1", "unavailable": True}]}
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        # The bot misses these two, so only READY tells about them.
        discord.ready = {
            "guilds": [
                {"id": "1", "unavailable": True},
                {"id": "2", "unavailable": True},
            ]
        }
        await discord.connection.close(4009)
        await fake_discord.until(lambda: len(discord.sessions) == 2)
        for number in (1, 2):
            await discord.send("GUILD_CREATE", server(number))
            assert not (await next_server(client)).is_new


async def test_a_new_server_can_act_and_fits_into_a_cache(discord) -> None:
    memory = cache.Cache()
    rest = recorder.Recorder()
    async with asyncio.timeout(5), connect(discord, rest=rest) as client:
        await discord.send("GUILD_CREATE", server(5))
        event = await next_server(client)
        memory.feed(event)
        await event.create_role(name="Helper")

    assert event.is_new
    assert rest.last[0] == "create_guild_role"
    assert memory.guilds[5].name == "Server 5"


def test_an_event_without_a_gateway_is_not_new() -> None:
    event = events.decode("GUILD_CREATE", b'{"id": "1"}')

    assert isinstance(event, events.GuildCreate)
    assert event.is_new is False
