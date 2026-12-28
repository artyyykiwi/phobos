"""What goes out first when more waits than Discord allows."""

import asyncio
from collections.abc import AsyncIterator
import json

import pytest

import fake_discord
from phobos import errors
from phobos import gateway
from phobos import intents
from phobos.gateway import limits
from phobos.gateway import queues

Opcode = fake_discord.Opcode


class Line:
    """A connection that only writes down what it would send, and when."""

    def __init__(self, outbox: queues.Outbox) -> None:
        self.outbox = outbox
        self.limiter = limits.SendLimiter()
        self.sent: list[tuple[float, bytes]] = []
        self.started = asyncio.get_running_loop().time()

    @property
    def texts(self) -> list[bytes]:
        return [raw for _, raw in self.sent]

    async def speak(self) -> None:
        clock = asyncio.get_running_loop()
        while True:
            raw = await self.outbox.next(self.limiter)
            self.limiter.count(clock.time())
            self.sent.append((clock.time() - self.started, raw))
            self.outbox.remove(raw)

    async def speak_for(self, seconds: float) -> None:
        job = asyncio.create_task(self.speak())
        await asyncio.sleep(seconds)
        job.cancel()
        await asyncio.wait([job])


def in_jumps(program) -> None:
    """Runs a program whose clock jumps, so a minute takes no time."""
    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())


def ask(outbox: queues.Outbox, count: int) -> None:
    """Puts in as many questions for members."""
    for number in range(count):
        outbox.put(b"question %d" % number, opcode=8)


def test_a_presence_and_a_voice_call_go_before_questions() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        ask(outbox, 3)
        outbox.put(b"join", opcode=4)
        outbox.put(b"presence", opcode=3)
        outbox.put(b"leave", opcode=4)
        line = Line(outbox)
        await line.speak_for(1)

        assert line.texts == [
            b"presence",
            b"join",
            b"leave",
            b"question 0",
            b"question 1",
            b"question 2",
        ]

    in_jumps(program)


def test_a_thousand_questions_leave_room_for_what_is_urgent() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        ask(outbox, 1000)
        line = Line(outbox)
        speaking = asyncio.create_task(line.speak_for(100))
        await asyncio.sleep(5)
        assert len(line.sent) == 90
        for number in range(20):
            outbox.put(b"join %d" % number, opcode=4)
        await asyncio.sleep(1)
        assert line.texts[90:] == [b"join %d" % number for number in range(20)]

        # Nothing is lost, and Discord never gets too much.
        await speaking
        assert len(line.sent) == 200
        times = [when for when, _ in line.sent]
        for first, last in zip(times, times[110:], strict=False):
            assert last - first >= 60

    in_jumps(program)


def test_only_five_changes_of_the_presence_go_out_in_twenty_seconds() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        line = Line(outbox)
        speaking = asyncio.create_task(line.speak_for(100))
        for number in range(50):
            outbox.put(b"%d" % number, opcode=3)
            await asyncio.sleep(1)
        # A presence that waits does not hold up the others.
        outbox.put(b"join", opcode=4)
        await asyncio.sleep(0.5)
        assert line.texts[-1] == b"join"
        await speaking

        changes = [each for each in line.sent if each[1] != b"join"]
        assert [int(raw) for _, raw in changes[:5]] == [0, 1, 2, 3, 4]
        assert int(changes[5][1]) in {20, 21}  # The newest, not 5.
        assert int(changes[-1][1]) == 49
        for early, late in zip(changes, changes[5:], strict=False):
            assert late[0] - early[0] > 20

    in_jumps(program)


def test_the_limit_for_the_presence_goes_on_in_a_new_connection() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        for number in range(5):
            outbox.put(b"%d" % number, opcode=3)
            await Line(outbox).speak_for(0.1)
        outbox.put(b"late", opcode=3)
        line = Line(outbox)
        await line.speak_for(20)
        assert line.sent == []
        await line.speak_for(5)
        assert line.texts == [b"late"]

    in_jumps(program)


def test_a_frame_stays_until_it_went_out() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        limiter = limits.SendLimiter()
        outbox.put(b"old", opcode=3)
        raw = await outbox.next(limiter)
        outbox.put(b"new", opcode=3)
        outbox.remove(raw)
        assert await outbox.next(limiter) == b"new"
        outbox.remove(b"new")
        for opcode, text in ((8, b"question"), (4, b"join")):
            outbox.put(text, opcode=opcode)
            outbox.put(text + b" 2", opcode=opcode)
            assert await outbox.next(limiter) is text
            assert await outbox.next(limiter) is text
            outbox.remove(text)
            assert await outbox.next(limiter) == text + b" 2"

    in_jumps(program)


def test_an_ended_outbox_takes_nothing() -> None:
    async def program() -> None:
        outbox = queues.Outbox()
        outbox.end(errors.NotConnectedError("over"))
        with pytest.raises(errors.NotConnectedError, match="over"):
            outbox.put(b"join", opcode=4)

    in_jumps(program)


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeGateway]:
    async with fake_discord.FakeGateway() as fake:
        yield fake


async def test_a_voice_call_overtakes_questions_on_a_real_line(
    discord,
) -> None:
    client = gateway.GatewayClient(
        discord.token,
        intents=intents.Intents.GUILDS | intents.Intents.GUILD_MEMBERS,
        url=discord.url,
    )
    async with asyncio.timeout(10), client:
        await anext(client)
        for guild_id in range(300):
            await client.request_guild_members(guild_id)
        await client.update_voice_state(7, 1)
        await client.update_presence(gateway.playing("chess"))
        line = discord.connection
        await fake_discord.until(lambda: line.payloads(Opcode.UPDATE_PRESENCE))
        # The greeting is one of the 90.
        await fake_discord.until(
            lambda: len(line.payloads(Opcode.REQUEST_GUILD_MEMBERS)) >= 87
        )

    early = [frame.opcode for frame in line.received[1:4]]
    assert Opcode.UPDATE_VOICE_STATE in early
    assert Opcode.UPDATE_PRESENCE in early
    assert len(line.payloads(Opcode.REQUEST_GUILD_MEMBERS)) == 87
    [shown] = line.payloads(Opcode.UPDATE_PRESENCE)
    assert json.dumps(shown["activities"]) == '[{"name": "chess", "type": 0}]'
