"""Many connections act like one, against a small Discord."""

import asyncio
from collections.abc import AsyncIterator, Iterator
import functools
import inspect
import time

import pytest

import fake_discord
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import models
from phobos import sharding
from phobos.gateway import limits
from phobos.sharding import turns

Opcode = fake_discord.Opcode

PAUSE = 0.2
MARGIN = 0.05


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeGateway]:
    """Counts starts like Discord, but with a shorter pause."""
    async with fake_discord.FakeGateway() as fake:
        fake.max_concurrency = 1
        # Both sides share a computer, so messages take nearly no time.
        fake.start_pause = PAUSE * 0.9
        yield fake


@pytest.fixture(autouse=True)
def quick(monkeypatch) -> None:
    """Shortens every wait."""
    backoff = functools.partial(limits.Backoff, first=0.05)
    monkeypatch.setattr(limits, "Backoff", backoff)
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 0.2)
    monkeypatch.setattr("phobos.sharding.turns._PAUSE", PAUSE)
    monkeypatch.setattr("phobos.sharding.turns._MARGIN", MARGIN)


@pytest.fixture(autouse=True)
def log(caplog) -> Iterator[pytest.LogCaptureFixture]:
    """Collects every line, and checks that none shows the token."""
    caplog.set_level("DEBUG")
    yield caplog
    assert "fake-token" not in caplog.text


def connect(discord, count: int, **more) -> sharding.ShardedGateway:
    wanted = {"intents": intents.Intents.GUILDS} | more
    return sharding.ShardedGateway(
        discord.token, count=count, url=discord.url, **wanted
    )


async def take(many, count: int) -> list[events.Event]:
    return [await anext(many) for _ in range(count)]


def shard_of(event: events.Event) -> int:
    """Reads the number from READY."""
    assert isinstance(event, events.Ready)
    assert event.shard is not None
    return event.shard[0]


def guild_of(shard: int, count: int) -> int:
    """Makes the ID of a server that belongs to a shard."""
    return ((shard + 3 * count) << 22) + 12_345


async def meet(discord, count: int) -> None:
    """Waits until so many shards can talk, also if they never start."""
    await fake_discord.until(lambda: len(discord.connections) == count)
    for connection in discord.connections:
        await connection.send(Opcode.HEARTBEAT)
    await fake_discord.until(
        lambda: all(connection.received for connection in discord.connections)
    )


# One stream


async def test_the_events_of_all_shards_come_in_one_stream(discord):
    discord.max_concurrency = 3
    async with (
        asyncio.timeout(5),
        connect(discord, 3, max_concurrency=3) as many,
    ):
        ready = await take(many, 3)
        assert sorted(map(shard_of, ready)) == [0, 1, 2]
        for number in range(3):
            session = discord.find_session(number)
            await session.send("GUILD_DELETE", {"id": str(number)})
        gone = await take(many, 3)

    assert {event.id for event in gone} == {0, 1, 2}
    assert [s.identify["intents"] for s in discord.sessions] == [1, 1, 1]


async def test_the_events_of_one_shard_keep_their_order(discord):
    async with asyncio.timeout(10), connect(discord, 1) as many:
        await anext(many)
        for number in range(500):
            await discord.send("COUNT", number)
        seen = await take(many, 500)

    assert [event.data for event in seen] == [b"%d" % n for n in range(500)]


async def test_a_busy_shard_does_not_push_out_a_quiet_one(discord):
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(10),
        connect(discord, 2, max_concurrency=2) as many,
    ):
        await take(many, 2)
        busy, quiet = discord.find_session(0), discord.find_session(1)
        for number in range(1_000):
            await busy.send("BUSY", number)
        await busy.connection.send(Opcode.HEARTBEAT)
        await fake_discord.until(
            lambda: 1_001 in busy.connection.payloads(Opcode.HEARTBEAT)
        )
        for number in range(10):
            await quiet.send("QUIET", number)
        await quiet.connection.send(Opcode.HEARTBEAT)
        await fake_discord.until(
            lambda: 11 in quiet.connection.payloads(Opcode.HEARTBEAT)
        )

        seen = [event.name for event in await take(many, 30)]

    assert seen.count("QUIET") == 10


async def test_a_loop_body_that_never_waits_lets_heartbeats_out(discord):
    def work() -> None:
        time.sleep(0.002)  # Something like SQLite or `print`.

    discord.heartbeat_interval = 0.1
    async with asyncio.timeout(10), connect(discord, 1) as many:
        await anext(many)
        for number in range(300):
            await discord.send("COUNT", number)
        beats = functools.partial(
            discord.connection.payloads, Opcode.HEARTBEAT
        )
        await fake_discord.until(lambda: 301 in beats())
        before = len(beats())
        for _ in range(300):
            await anext(many)
            work()

        assert len(beats()) >= before + 3


async def test_lost_events_are_counted_for_all_shards(discord, monkeypatch):
    monkeypatch.setattr("phobos.gateway.client._MOST_EVENTS", 5)
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(5),
        connect(discord, 2, max_concurrency=2) as many,
    ):
        await take(many, 2)
        assert many.dropped == 0
        for number in range(2):
            for _ in range(20):
                await discord.find_session(number).send("COUNT", 1)
        # One event waits in the stream, and one more for each shard.
        await fake_discord.until(lambda: many.dropped >= 40 - 5 - 5 - 3)


def test_a_bot_can_take_either_gateway():
    one, many = gateway.GatewayClient, sharding.ShardedGateway
    public = {name for name in vars(one) if not name.startswith("_")}
    public |= {"__aenter__", "__aexit__", "__aiter__", "__anext__"}

    assert public <= vars(many).keys()
    values = {"dropped", "intents", "is_connected", "latency"}
    for name in public - values:
        assert inspect.signature(getattr(one, name)) == inspect.signature(
            getattr(many, name)
        )


# Turns


def start_times(numbers, *, most: int, arrive=None) -> dict[int, float]:
    """Says after how many seconds each shard may start."""
    times = {}

    async def shard(line: turns.Turns, number: int) -> None:
        clock = asyncio.get_running_loop()
        begin = clock.time()
        await line.wait_for_group(number)
        await asyncio.sleep(arrive(number) if arrive else 0)
        await line.take(number)
        times[number] = round(clock.time() - begin, 3)

    async def program() -> None:
        line = turns.Turns(numbers, most=most)
        await asyncio.gather(*(shard(line, number) for number in numbers))

    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())
    return times


@pytest.fixture
def real_pause(monkeypatch) -> None:
    """Undoes `quick`. The clock of a `JumpingLoop` is always exact.

    Nothing travels there either, so only Discord's own number is left.
    """
    monkeypatch.undo()
    monkeypatch.setattr("phobos.sharding.turns._TICK", 0)
    monkeypatch.setattr("phobos.sharding.turns._MARGIN", 0)


@pytest.mark.usefixtures("real_pause")
def test_a_turn_comes_every_five_seconds():
    assert start_times(range(4), most=1) == {0: 0, 1: 5, 2: 10, 3: 15}


@pytest.mark.usefixtures("real_pause")
def test_groups_start_together_as_in_the_documentation():
    # The example with 32 shards and max_concurrency 16.
    times = start_times(range(32), most=16)

    assert times == {n: 0 if n < 16 else 5 for n in range(32)}


@pytest.mark.usefixtures("real_pause")
def test_groups_start_in_order_also_when_a_lower_one_is_slow():
    # Shard 1 needs 7 seconds to connect. The second group must wait.
    times = start_times(range(6), most=2, arrive=lambda n: 7 * (n == 1))

    assert times == {0: 0, 1: 7, 2: 7, 3: 12, 4: 12, 5: 17}


@pytest.mark.usefixtures("real_pause")
def test_one_process_of_many_starts_only_its_own_shards():
    assert start_times(range(8, 12), most=2) == {8: 0, 9: 0, 10: 5, 11: 5}
    assert start_times([3, 9, 17], most=4) == {3: 0, 9: 0, 17: 5}


@pytest.mark.usefixtures("real_pause")
def test_a_late_clock_lets_no_shard_start_early(monkeypatch):
    # The clock may be a tick late, and a sleep a tick too short.
    monkeypatch.setattr("phobos.sharding.turns._TICK", 0.016)

    assert start_times(range(3), most=1) == {0: 0, 1: 5.032, 2: 10.064}


def test_a_slow_first_message_makes_no_second_one_too_early(monkeypatch):
    # Discord counts the seconds between two messages as they arrive.
    monkeypatch.undo()
    times = start_times(range(3), most=1)

    assert min(times[1], times[2] - times[1]) >= 5.2


async def test_shards_start_in_turns(discord):
    async with asyncio.timeout(5), connect(discord, 3) as many:
        order = [shard_of(event) for event in await take(many, 3)]

    assert order == [0, 1, 2]
    assert [session.shard for session in discord.sessions] == [
        (0, 3),
        (1, 3),
        (2, 3),
    ]
    assert discord.refused_starts == 0
    first, second, third = (s.started_at for s in discord.sessions)
    assert second - first >= PAUSE * 0.9
    assert third - second >= PAUSE * 0.9


async def test_groups_of_max_concurrency_start_together(discord):
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(5),
        connect(discord, 4, max_concurrency=2) as many,
    ):
        order = [shard_of(event) for event in await take(many, 4)]

    assert set(order[:2]) == {0, 1}
    assert discord.refused_starts == 0
    times = [discord.find_session(number).started_at for number in range(4)]
    assert abs(times[1] - times[0]) < PAUSE / 2
    assert abs(times[3] - times[2]) < PAUSE / 2
    assert min(times[2:]) - max(times[:2]) >= PAUSE * 0.8


async def test_a_shard_connects_only_when_its_turn_is_near(discord):
    async with asyncio.timeout(5), connect(discord, 3) as many:
        for number in range(3):
            assert shard_of(await anext(many)) == number
            assert len(discord.connections) <= number + 2

    waits = [
        session.started_at - session.connection.opened_at
        for session in discord.sessions
    ]
    assert max(waits) < (PAUSE + MARGIN) * 1.5


async def test_a_shard_that_is_lost_while_it_waits_still_starts(discord):
    async with asyncio.timeout(5), connect(discord, 3) as many:
        await anext(many)
        await fake_discord.until(lambda: len(discord.connections) == 2)
        discord.connection.drop()
        others = [shard_of(event) for event in await take(many, 2)]

    assert others == [1, 2]
    assert discord.refused_starts == 0


async def test_resuming_needs_no_turn(discord, monkeypatch):
    async with asyncio.timeout(5), connect(discord, 2) as many:
        await take(many, 2)
        # From now on, nobody could start a new session.
        monkeypatch.setattr("phobos.sharding.turns._PAUSE", 60)
        for session in discord.sessions:
            session.connection.drop()
        resumed = await take(many, 2)

    assert all(isinstance(event, events.Resumed) for event in resumed)
    assert len(discord.sessions) == 2


async def test_a_new_session_waits_for_its_turn_too(discord):
    async with asyncio.timeout(5), connect(discord, 3) as many:
        await take(many, 2)
        # Shard 0 loses its session while shard 2 still waits.
        await discord.sessions[0].connection.close(4009)
        ready = [shard_of(event) for event in await take(many, 2)]

    assert sorted(ready) == [0, 2]
    assert discord.refused_starts == 0


# The right shard


async def test_a_voice_command_goes_to_the_shard_that_owns_the_server(
    discord,
):
    discord.max_concurrency = 4
    async with (
        asyncio.timeout(5),
        connect(discord, 4, max_concurrency=4) as many,
    ):
        await take(many, 4)
        for number in range(4):
            guild = guild_of(number, 4)
            await many.update_voice_state(guild, 5, self_deaf=True)
        await many.update_voice_state(guild_of(2, 4), None)
        sent = [
            discord.find_session(number).connection.payloads
            for number in range(4)
        ]
        await fake_discord.until(
            lambda: sum(len(p(Opcode.UPDATE_VOICE_STATE)) for p in sent) == 5
        )

    joins = [payloads(Opcode.UPDATE_VOICE_STATE) for payloads in sent]
    assert [[int(j["guild_id"]) >> 22 for j in some] for some in joins] == [
        [12],
        [13],
        [14, 14],
        [15],
    ]
    assert joins[3] == [
        {
            "guild_id": str(guild_of(3, 4)),
            "channel_id": "5",
            "self_mute": False,
            "self_deaf": True,
        }
    ]
    assert joins[2][1]["channel_id"] is None


async def test_a_voice_command_waits_for_a_shard_that_has_not_started(
    discord,
):
    async with asyncio.timeout(5), connect(discord, 2) as many:
        # Nothing has connected at this moment, and shard 1 waits.
        await many.update_voice_state(guild_of(1, 2), 5)
        await take(many, 2)
        payloads = discord.find_session(1).connection.payloads
        await fake_discord.until(lambda: payloads(Opcode.UPDATE_VOICE_STATE))
        await many.update_voice_state(guild_of(1, 2), None)
        await fake_discord.until(
            lambda: len(payloads(Opcode.UPDATE_VOICE_STATE)) == 2
        )

    joined = payloads(Opcode.UPDATE_VOICE_STATE)
    assert [each["channel_id"] for each in joined] == ["5", None]
    first = discord.find_session(0).connection
    assert not first.payloads(Opcode.UPDATE_VOICE_STATE)


async def test_a_server_of_another_process_raises(discord):
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(5),
        connect(discord, 4, numbers=[1, 3], max_concurrency=2) as many,
    ):
        ready = [shard_of(event) for event in await take(many, 2)]
        with pytest.raises(ValueError, match=r"shard 2.*numbers"):
            await many.update_voice_state(guild_of(2, 4), 5)

    assert sorted(ready) == [1, 3]


async def test_each_server_leads_to_its_own_connection(discord):
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(5),
        connect(discord, 4, numbers=[1, 3], max_concurrency=2) as many,
    ):
        await take(many, 2)
        first, third = (many.find_shard(guild_of(each, 4)) for each in (1, 3))
        assert first is not third
        assert first.is_connected
        assert third.is_connected
        discord.is_silent = True
        discord.find_session(3).connection.drop()
        await fake_discord.until(lambda: not many.is_connected)

        assert first.is_connected
        assert not third.is_connected
        with pytest.raises(ValueError, match=r"shard 2.*numbers"):
            many.find_shard(guild_of(2, 4))


REQUESTS = {
    "request_guild_members": (8, lambda guild: (guild,)),
    "request_soundboard_sounds": (31, lambda guild: ([guild],)),
    "request_channel_info": (43, lambda guild: (guild,)),
}


@pytest.mark.parametrize("name", REQUESTS)
async def test_a_request_goes_to_the_shard_that_owns_the_server(discord, name):
    opcode, arguments = REQUESTS[name]
    async with (
        asyncio.timeout(5),
        connect(discord, 2, intents=intents.Intents.GUILD_MEMBERS) as many,
    ):
        # Shard 1 has not started yet. It gets the request later.
        request = getattr(many, name)
        await request(*arguments(guild_of(1, 2)))
        await take(many, 2)
        await request(*arguments(guild_of(0, 2)))
        lines = [discord.find_session(n).connection for n in range(2)]
        await fake_discord.until(
            lambda: all(line.payloads(opcode) for line in lines)
        )

    for number, line in enumerate(lines):
        [payload] = line.payloads(opcode)
        assert str(guild_of(number, 2)) in str(payload)


async def test_sounds_of_many_servers_are_asked_of_their_shards(discord):
    guilds = [
        guild_of(number, 2) + extra for extra in (0, 1) for number in (0, 1)
    ]
    async with asyncio.timeout(5), connect(discord, 2) as many:
        await take(many, 2)
        await many.request_soundboard_sounds(iter(guilds))
        await many.request_soundboard_sounds([])
        lines = [discord.find_session(n).connection for n in range(2)]
        await fake_discord.until(
            lambda: all(line.payloads(31) for line in lines)
        )

    assert [line.payloads(31) for line in lines] == [
        [{"guild_ids": [str(guilds[0]), str(guilds[2])]}],
        [{"guild_ids": [str(guilds[1]), str(guilds[3])]}],
    ]


async def test_sounds_of_a_server_from_another_process_send_nothing(discord):
    async with asyncio.timeout(5), connect(discord, 2, numbers=[0]) as many:
        await take(many, 1)
        with pytest.raises(ValueError, match=r"shard 1.*numbers"):
            await many.request_soundboard_sounds(
                [guild_of(0, 2), guild_of(1, 2)]
            )
        await many.request_channel_info(guild_of(0, 2))
        line = discord.connection
        await fake_discord.until(lambda: line.payloads(43))

    assert not line.payloads(31)


async def test_a_wrong_request_raises_before_its_shard_starts(discord):
    # Later, it would end all shards.
    async with asyncio.timeout(5), connect(discord, 2) as many:
        guild = guild_of(1, 2)
        with pytest.raises(ValueError, match="there are 0"):
            await many.request_guild_members(guild, user_ids=[])
        with pytest.raises(ValueError, match="GUILD_MEMBERS"):
            await many.request_guild_members(guild)
        with pytest.raises(errors.PayloadTooLargeError):
            await many.request_soundboard_sounds([guild] * 400)

        assert {shard_of(each) for each in await take(many, 2)} == {0, 1}


async def test_a_request_for_members_keeps_every_choice(discord):
    wanted = intents.Intents.GUILD_PRESENCES
    async with (
        asyncio.timeout(5),
        connect(discord, 1, intents=wanted) as many,
    ):
        await take(many, 1)
        await many.request_guild_members(
            1, query="ad", limit=5, presences=True, nonce="a"
        )
        line = discord.connection
        await fake_discord.until(lambda: line.payloads(8))

    assert line.payloads(8) == [
        {
            "guild_id": "1",
            "query": "ad",
            "limit": 5,
            "presences": True,
            "nonce": "a",
        }
    ]


async def test_people_that_come_from_an_iterator_survive_the_wait(discord):
    async with asyncio.timeout(5), connect(discord, 2) as many:
        await many.request_guild_members(guild_of(1, 2), user_ids=iter([5, 6]))
        await take(many, 2)
        line = discord.find_session(1).connection
        await fake_discord.until(lambda: line.payloads(8))

    assert line.payloads(8)[0]["user_ids"] == ["5", "6"]


async def test_a_presence_goes_to_every_shard(discord):
    def shown(number: int) -> list[str]:
        """What this shard showed, from its greeting to the end."""
        session = discord.find_session(number)
        later = session.connection.payloads(3)
        return [
            each["status"] for each in [session.identify["presence"], *later]
        ]

    def show(status: models.Status) -> gateway.Presence:
        return gateway.Presence(status=status)

    first = show(models.Status.DND)
    async with (
        asyncio.timeout(5),
        connect(discord, 2, presence=first) as many,
    ):
        assert shard_of(await anext(many)) == 0
        # Shard 1 still waits for its turn.
        await many.update_presence(show(models.Status.INVISIBLE))
        await many.update_presence(show(models.Status.ONLINE))
        assert shard_of(await anext(many)) == 1
        await fake_discord.until(
            lambda: shown(0)[-1] == shown(1)[-1] == "online"
        )

    assert shown(0)[0] == "dnd"


# The end


async def test_one_refused_shard_stops_the_loop_with_its_error(discord, log):
    discord.max_concurrency = 3
    discord.refusals = {1: 4010}
    discord.start_pause = 0
    seen = []
    async with (
        asyncio.timeout(5),
        connect(discord, 3, max_concurrency=3) as many,
    ):
        with pytest.raises(errors.GatewayClosedError, match="4010") as caught:
            async for event in many:
                seen.append(event)
        # The others leave at once, before the block ends.
        await fake_discord.until(
            lambda: not any(c.is_open for c in discord.connections)
        )
        with pytest.raises(errors.GatewayClosedError):
            await anext(many)
        with pytest.raises(errors.GatewayClosedError):
            await many.update_voice_state(guild_of(0, 3), 5)

    assert caught.value.code == 4010
    assert "Shard 1 of 3" in log.text
    codes = [connection.close_code for connection in discord.connections]
    assert codes.count(1000) == 2


async def test_the_last_event_comes_before_the_error(discord, log):
    async with asyncio.timeout(5), connect(discord, 1) as many:
        await anext(many)
        await discord.send("LAST")
        await discord.connection.close(4014)
        await fake_discord.until(lambda: "Shard 0 of 1" in log.text)

        assert (await anext(many)).name == "LAST"
        with pytest.raises(errors.GatewayClosedError):
            await anext(many)


async def test_a_refusal_after_hours_stops_the_loop_too(discord):
    discord.max_concurrency = 2
    async with (
        asyncio.timeout(5),
        connect(discord, 2, max_concurrency=2) as many,
    ):
        await take(many, 2)
        await discord.find_session(1).connection.close(4014)
        with pytest.raises(errors.GatewayClosedError, match="4014"):
            await anext(many)
        other = discord.find_session(0).connection
        await fake_discord.until(lambda: other.close_code == 1000)


async def test_leaving_after_a_refusal_waits_for_every_goodbye(discord):
    discord.max_concurrency = None
    for steps in range(10):
        discord.sessions.clear()
        async with (
            asyncio.timeout(5),
            connect(discord, 3, max_concurrency=3) as many,
        ):
            await take(many, 3)
            await discord.sessions[0].connection.close(4014)
            with pytest.raises(errors.GatewayClosedError):
                await anext(many)
            for _ in range(steps):  # The others say goodbye meanwhile.
                await asyncio.sleep(0)

        names = [repr(task.get_coro()) for task in asyncio.all_tasks()]
        assert not [name for name in names if "GatewayClient" in name]
        others = [session.connection for session in discord.sessions[1:]]
        assert [each.close_code for each in others] == [1000, 1000]


async def test_a_wrong_token_is_tried_only_once(discord):
    async with (
        asyncio.timeout(5),
        sharding.ShardedGateway(
            "wrong", intents=intents.Intents(0), count=5, url=discord.url
        ) as many,
    ):
        with pytest.raises(errors.GatewayClosedError, match="4004"):
            await anext(many)

    # Discord counts greetings. The next shard may have said nothing.
    greetings = [c.payloads(Opcode.IDENTIFY) for c in discord.connections]
    assert sum(map(len, greetings)) == 1
    assert len(discord.connections) <= 2


@pytest.mark.parametrize("way", ["break", "error", "cancel"])
@pytest.mark.parametrize("ready", [0, 1, 3])
async def test_leaving_closes_every_shard_with_1000(discord, way, ready):
    async def use() -> None:
        async with connect(discord, 3, max_concurrency=3) as many:
            await meet(discord, 3)
            await take(many, ready)
            if way == "error":
                raise ZeroDivisionError
            if way == "cancel":
                asyncio.current_task().cancel()
                await asyncio.sleep(1)

    discord.max_concurrency = 3
    async with asyncio.timeout(5):
        (result,) = await asyncio.gather(use(), return_exceptions=True)
        await fake_discord.until(
            lambda: all(c.close_code for c in discord.connections)
        )

    assert [c.close_code for c in discord.connections] == [1000] * 3
    expected = {"error": ZeroDivisionError, "cancel": asyncio.CancelledError}
    assert isinstance(result, expected.get(way, type(None)))


async def test_leaving_at_any_moment_ends_and_leaves_nothing(discord):
    before = asyncio.all_tasks()
    for steps in range(30):
        async with asyncio.timeout(3), connect(discord, 4, max_concurrency=2):
            for _ in range(steps):
                await asyncio.sleep(0.0005)

    clients = asyncio.all_tasks() - before
    assert not [task for task in clients if "phobos" in repr(task)]


async def test_leaving_while_a_timeout_ends_works(discord, monkeypatch):
    monkeypatch.setattr("phobos.gateway.sockets._OPEN_SECONDS", 0)
    for steps in range(20):
        async with asyncio.timeout(3), connect(discord, 1):
            for _ in range(steps):
                await asyncio.sleep(0)


async def test_shards_leave_at_the_same_time(discord, monkeypatch):
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 0.5)
    discord.is_silent = True  # Nobody answers the goodbye.
    clock = asyncio.get_running_loop()
    async with asyncio.timeout(5):
        async with connect(discord, 6, max_concurrency=6):
            await meet(discord, 6)
            begin = clock.time()

    assert clock.time() - begin < 1.5


async def test_the_end_of_the_program_closes_with_1000(discord):
    async def program() -> None:
        is_ready = asyncio.Event()

        async def listen() -> None:
            async with connect(discord, 2, max_concurrency=2) as many:
                await take(many, 2)
                is_ready.set()
                await anext(many)

        task = asyncio.create_task(listen())
        await is_ready.wait()
        assert not task.done()

    discord.max_concurrency = 2
    discord.start_pause = 0
    # `asyncio.run` cancels all tasks at once, in a random order.
    for _ in range(10):
        await asyncio.to_thread(asyncio.run, program())
        await fake_discord.until(
            lambda: all(c.close_code for c in discord.connections)
        )

    codes = [connection.close_code for connection in discord.connections]
    assert codes == [1000] * 20


async def test_a_cancel_from_outside_while_leaving_is_not_lost(
    discord, monkeypatch
):
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 2)
    discord.is_silent = True
    went_on = asyncio.Event()

    async def use() -> None:
        async with connect(discord, 2, max_concurrency=2):
            await meet(discord, 2)
        went_on.set()

    task = asyncio.create_task(use())
    await fake_discord.until(
        lambda: any(c.close_code for c in discord.connections)
    )
    task.cancel()

    async with asyncio.timeout(1):
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not went_on.is_set()


async def test_using_it_outside_the_block_raises(discord):
    many = connect(discord, 1)
    for _ in ("before", "after"):
        with pytest.raises(errors.NotConnectedError, match="ShardedGateway"):
            await anext(many)
        with pytest.raises(errors.NotConnectedError, match="ShardedGateway"):
            await many.update_voice_state(1, 2)
        if not discord.connections:
            async with asyncio.timeout(5), many:
                await anext(many)
                await discord.send("LEFT_OVER")
                await fake_discord.until(lambda: many._stream._event)


async def test_a_loop_in_another_task_ends_with_the_block(discord):
    async with asyncio.timeout(5), connect(discord, 1) as many:
        await anext(many)
        waiting = [asyncio.create_task(anext(many)) for _ in range(2)]
        await asyncio.sleep(0)

    async with asyncio.timeout(1):
        for task in waiting:
            with pytest.raises(errors.NotConnectedError):
                await task


async def test_entering_twice_raises(discord):
    async with asyncio.timeout(5), connect(discord, 1) as many:
        with pytest.raises(errors.AlreadyUsedError, match="ShardedGateway"):
            async with many:
                pass
        await anext(many)  # The first block still works.
    with pytest.raises(errors.AlreadyUsedError):
        async with many:
            pass


# Mistakes


@pytest.mark.parametrize(
    ("wrong", "text"),
    [
        ({"count": 0}, "count"),
        ({"count": 4, "numbers": []}, "numbers"),
        ({"count": 4, "numbers": range(1, 5)}, "from 0 to 3"),
        ({"count": 4, "numbers": [-1]}, "from 0 to 3"),
        ({"count": 4, "max_concurrency": 0}, "max_concurrency"),
        ({"count": 4, "url": "https://discord.com"}, "url"),
    ],
)
def test_an_impossible_number_raises_at_once(wrong, text):
    with pytest.raises(ValueError, match=text):
        sharding.ShardedGateway("x", intents=intents.Intents(0), **wrong)


def test_an_impossible_token_raises_at_once():
    with pytest.raises(ValueError, match="token"):
        sharding.ShardedGateway("", intents=intents.Intents(0), count=1)
