"""The whole gateway client against a small Discord on this computer."""

import asyncio
from collections.abc import AsyncIterator, Iterator
import contextlib
import functools
import gc
import itertools
import random
import time

import aiohttp
from aiohttp import test_utils
from aiohttp import web
import pytest

import fake_discord
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import models
from phobos.gateway import limits

Opcode = fake_discord.Opcode


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeGateway]:
    async with fake_discord.FakeGateway() as fake:
        yield fake


@pytest.fixture(autouse=True)
def log(caplog) -> Iterator[pytest.LogCaptureFixture]:
    """Collects every line, and checks that none shows the token."""
    caplog.set_level("DEBUG")
    yield caplog
    # `caplog.text` is empty again by now.
    lines = [caplog.handler.format(e) for e in caplog.get_records("call")]
    assert not [line for line in lines if "fake-token" in line]


@pytest.fixture(autouse=True)
def quick_return(monkeypatch) -> None:
    """Shortens the waits that grow and the goodbye, to be fast."""
    quick = functools.partial(limits.Backoff, first=0.05)
    monkeypatch.setattr(limits, "Backoff", quick)
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 0.2)


def connect(discord, **more) -> gateway.GatewayClient:
    return gateway.GatewayClient(
        discord.token,
        intents=intents.Intents.GUILD_MESSAGES,
        url=discord.url,
        **more,
    )


def connect_to(url: str) -> gateway.GatewayClient:
    return gateway.GatewayClient(
        "fake-token", intents=intents.Intents(0), url=url
    )


@contextlib.asynccontextmanager
async def serve(answer) -> AsyncIterator[str]:
    """Runs a server that is stranger than the fake can be."""
    app = web.Application()
    app.router.add_get("/", answer)
    async with test_utils.TestServer(app) as server:
        yield str(server.make_url("")).replace("http", "ws")


READY = {"user": {"id": "1"}, "session_id": "s1"}


def message(text: str) -> dict:
    return {
        "id": "300",
        "channel_id": "200",
        "author": {"id": "100", "username": "ada"},
        "content": text,
    }


async def meet(discord) -> fake_discord.FakeConnection:
    """Waits until a silent server and the client can talk."""
    await fake_discord.until(lambda: discord.connections)
    await discord.connection.send(Opcode.HEARTBEAT)
    await fake_discord.until(
        lambda: discord.connection.payloads(Opcode.HEARTBEAT)
    )
    return discord.connection


async def take(client, count: int) -> list[str]:
    """Reads events as short texts."""
    return [
        getattr(event, "content", type(event).__name__)
        for event in [await anext(client) for _ in range(count)]
    ]


# Events


@pytest.mark.parametrize("compress", [True, False])
@pytest.mark.parametrize("token", ["fake-token", models.Secret("fake-token")])
async def test_the_loop_yields_typed_events(discord, compress, token):
    seen = []
    async with (
        asyncio.timeout(5),
        gateway.GatewayClient(
            token,
            intents=intents.Intents.GUILD_MESSAGES,
            url=discord.url,
            compress=compress,
        ) as client,
    ):
        await discord.send("MESSAGE_CREATE", message("hi"))
        await discord.send("BRAND_NEW", {"id": "1"})
        async for event in client:
            seen.append(event)
            if isinstance(event, events.UnknownEvent):
                break

    ready, created, unknown = seen
    assert isinstance(ready, events.Ready)
    assert ready.user.id == 1
    assert isinstance(created, events.MessageCreate)
    assert created.author.username == "ada"
    assert unknown.name == "BRAND_NEW"
    assert ("compress" in discord.connection.query) == compress


async def test_the_first_words_are_what_discord_expects(discord):
    async with asyncio.timeout(5), connect(discord, shard=(1, 4)) as client:
        await anext(client)

    assert discord.connection.query == {
        "v": "10",
        "encoding": "json",
        "compress": "zlib-stream",
    }
    (identify,) = discord.connection.payloads(Opcode.IDENTIFY)
    assert identify.pop("properties").keys() == {"os", "browser", "device"}
    assert identify == {
        "token": "fake-token",
        "intents": 512,
        "shard": [1, 4],
    }


@pytest.mark.parametrize("piece_size", [1, 7, 1000])
async def test_compressed_data_arrives_in_any_pieces(discord, piece_size):
    discord.piece_size = piece_size
    text = "".join(random.choices("abcdefgh", k=5000))
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("MESSAGE_CREATE", message(text))
        await discord.send("MESSAGE_CREATE", message("next"))

        assert await take(client, 3) == ["Ready", text, "next"]


async def test_a_message_above_4_mib_arrives(discord):
    text = "x" * 5 * 1024 * 1024
    async with asyncio.timeout(5), connect(discord, compress=False) as client:
        await discord.send("MESSAGE_CREATE", message(text))

        assert await take(client, 2) == ["Ready", text]


async def test_a_slow_loop_body_keeps_the_connection(discord):
    discord.heartbeat_interval = 0.1
    async with asyncio.timeout(5), connect(discord) as client:
        async for _ in client:
            await asyncio.sleep(0.5)
            break
        await discord.send("MESSAGE_CREATE", message("still here"))
        assert await take(client, 1) == ["still here"]

    assert len(discord.connections) == 1
    assert len(discord.connection.payloads(Opcode.HEARTBEAT)) >= 4


async def test_a_loop_body_that_never_waits_lets_heartbeats_out(discord):
    def work() -> None:
        time.sleep(0.005)  # Something like SQLite or `print`.

    # Not shorter: on a busy computer, the client would reconnect.
    discord.heartbeat_interval = 0.4
    async with asyncio.timeout(10), connect(discord) as client:
        for number in range(300):
            await discord.send("COUNT", number)
        beats = functools.partial(
            discord.connection.payloads, Opcode.HEARTBEAT
        )
        # Now all events are in the client: READY has number 1.
        await fake_discord.until(lambda: 301 in beats())
        before = len(beats())

        for _ in range(301):
            await anext(client)
            work()

        assert len(beats()) >= before + 3
    assert len(discord.connections) == 1


async def test_a_full_queue_drops_the_oldest_and_counts_them(discord, log):
    async with asyncio.timeout(20), connect(discord) as client:
        for number in range(10_004):  # READY is one more.
            await discord.send("COUNT", number)
        await fake_discord.until(lambda: client.dropped, seconds=10)
        await fake_discord.until(lambda: client.dropped == 5)

        first = await anext(client)
        rest = [await anext(client) for _ in range(9_999)]

    assert first.data == b"4"
    assert rest[-1].data == b"10003"
    assert client.dropped == 5
    assert log.text.count("The loop is too slow") == 1


async def test_an_unreadable_event_is_named_and_skipped(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("MESSAGE_CREATE", {"id": "1", "content": "private"})
        await discord.connection.send(77, "private")
        await discord.send("MESSAGE_CREATE", message("fine"))

        assert await take(client, 2) == ["Ready", "fine"]

    assert len(discord.connections) == 1
    assert "Skipped the event MESSAGE_CREATE" in log.text
    assert "private" not in log.text


# Leaving


@pytest.mark.parametrize("is_busy", [True, False])
@pytest.mark.parametrize("way", ["break", "error", "cancel"])
async def test_leaving_closes_with_1000(discord, way, is_busy):
    async def use() -> None:
        async with connect(discord) as client:
            async for _ in client:
                if way == "break":
                    break
                if way == "error":
                    raise ZeroDivisionError
                asyncio.current_task().cancel()

    async def talk() -> None:
        while True:
            await discord.send("MESSAGE_CREATE", message("x" * 1000))
            await asyncio.sleep(0)

    noise = asyncio.create_task(talk()) if is_busy else None
    async with asyncio.timeout(5):
        (result,) = await asyncio.gather(use(), return_exceptions=True)
        await fake_discord.until(lambda: discord.connection.close_code)
    if noise:
        noise.cancel()

    assert discord.connection.close_code == 1000
    expected = {"error": ZeroDivisionError, "cancel": asyncio.CancelledError}
    assert isinstance(result, expected.get(way, type(None)))


async def test_the_goodbye_reaches_a_server_that_is_busy(monkeypatch):
    # The server is busy for longer than the short limit of this file.
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 2)
    codes = []

    async def answer(request: web.Request) -> web.WebSocketResponse:
        socket = web.WebSocketResponse(autoclose=False)
        await socket.prepare(request)
        request.transport.pause_reading()
        await socket.send_json({"op": 0, "t": "READY", "d": READY})
        for _ in range(20):
            await socket.send_json({"op": Opcode.HEARTBEAT_ACK})
            await asyncio.sleep(0.01)
        request.transport.resume_reading()
        codes.append((await socket.receive()).data)
        return socket

    async with asyncio.timeout(5), serve(answer) as url:
        async with connect_to(url) as client:
            await anext(client)
        await fake_discord.until(lambda: codes)

    assert codes == [1000]


async def test_the_end_of_the_program_closes_with_1000(discord):
    async def listen(is_ready: asyncio.Event) -> None:
        async with connect(discord) as client:
            async for _ in client:
                is_ready.set()

    async def program() -> None:
        is_ready = asyncio.Event()
        task = asyncio.create_task(listen(is_ready))
        await is_ready.wait()
        assert not task.done()

    # `asyncio.run` cancels all tasks at once, in a random order.
    for _ in range(10):
        await asyncio.to_thread(asyncio.run, program())
        await fake_discord.until(lambda: not discord.connection.is_open)

    codes = [connection.close_code for connection in discord.connections]
    assert codes == [1000] * 10


async def test_a_cancel_from_outside_while_leaving_is_not_lost(
    discord, monkeypatch
):
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 2)
    discord.is_silent = True  # Nobody answers the goodbye.
    went_on = asyncio.Event()

    async def use() -> None:
        async with connect(discord):
            await meet(discord)
        went_on.set()

    task = asyncio.create_task(use())
    await fake_discord.until(lambda: discord.connections)
    await fake_discord.until(lambda: discord.connection.close_code)
    task.cancel()

    async with asyncio.timeout(1):
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not went_on.is_set()


async def test_leaving_ends_even_if_nobody_answers_the_goodbye(discord):
    discord.is_silent = True
    async with asyncio.timeout(4), connect(discord):
        await meet(discord)

    assert discord.connection.close_code == 1000


async def test_leaving_during_a_goodbye_frees_everything(discord, monkeypatch):
    monkeypatch.setattr("phobos.gateway.connection._HELLO_SECONDS", 0.05)
    monkeypatch.setattr("phobos.gateway.sockets._CLOSE_SECONDS", 2)
    complaints = []
    loop = asyncio.get_running_loop()
    loop.set_debug(True)  # Now aiohttp complains about what stays open.
    loop.set_exception_handler(lambda _, context: complaints.append(context))
    discord.is_silent = True  # The goodbye gets no answer, so it takes time.
    async with asyncio.timeout(5), connect(discord):
        await fake_discord.until(
            lambda: discord.connections and discord.connection.close_code
        )

    gc.collect()
    assert not complaints


async def test_leaving_while_a_timeout_ends_works(discord, monkeypatch):
    monkeypatch.setattr("phobos.gateway.sockets._OPEN_SECONDS", 0)
    # The timeout cancels the task that leaving wants to cancel. Only
    # one of these moments is the right one.
    for steps in range(20):
        async with asyncio.timeout(3), connect(discord):
            for _ in range(steps):
                await asyncio.sleep(0)


async def test_leaving_wins_over_a_loss_at_the_same_moment(discord):
    # Some orders are hard to hit, so this tries many.
    for steps in range(40):
        async with asyncio.timeout(3), connect(discord) as client:
            await anext(client)
            discord.connection.drop()
            for _ in range(steps % 20):
                await asyncio.sleep(0)

    assert len(discord.connections) == 40


async def test_using_the_client_outside_the_block_raises(discord):
    client = connect(discord)
    for _ in ("before", "after"):
        with pytest.raises(errors.NotConnectedError, match="async with"):
            async for _ in client:
                pass
        with pytest.raises(errors.NotConnectedError, match="async with"):
            await client.update_voice_state(1, 2)
        if not discord.connections:
            async with asyncio.timeout(5), client:
                await anext(client)
                await discord.send("MESSAGE_CREATE", message("left over"))


async def test_a_loop_in_another_task_ends_with_the_block(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        waiting = asyncio.create_task(anext(client))
        await asyncio.sleep(0)

    async with asyncio.timeout(1):
        with pytest.raises(errors.NotConnectedError):
            await waiting


async def test_entering_twice_raises(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        with pytest.raises(errors.AlreadyUsedError, match="new client"):
            async with client:
                pass
        await anext(client)  # The first block still works.
    with pytest.raises(errors.AlreadyUsedError):
        async with client:
            pass


@pytest.mark.parametrize("shard", [(4, 4), (-1, 2), (0, 0)])
def test_an_impossible_shard_raises_at_once(shard):
    with pytest.raises(ValueError, match="shard"):
        gateway.GatewayClient("x", intents=intents.Intents(0), shard=shard)


@pytest.mark.parametrize(
    "url",
    [
        "https://discord.com",
        "wss://gateway.discord.gg/?v=10&encoding=json",
        "wss://gateway.discord.gg/#",
    ],
)
def test_a_wrong_address_raises_at_once(url):
    with pytest.raises(ValueError, match="wss://"):
        connect_to(url)


@pytest.mark.parametrize("token", ["", "abc\n", "a c", models.Secret("abc\n")])
def test_an_impossible_token_raises_at_once(token):
    with pytest.raises(ValueError, match="DISCORD_TOKEN") as caught:
        gateway.GatewayClient(token, intents=intents.Intents(0))
    assert "abc" not in str(caught.value)


# Losing the connection


async def test_a_drop_resumes_and_nothing_is_missed(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("MESSAGE_CREATE", message("one"))
        assert await take(client, 2) == ["Ready", "one"]

        discord.connection.drop()
        await discord.send("MESSAGE_CREATE", message("missed"))
        assert await take(client, 2) == ["missed", "Resumed"]

        await discord.send("MESSAGE_CREATE", message("three"))
        discord.connection.drop()
        assert await take(client, 2) == ["three", "Resumed"]

    first, second, third = discord.connections
    assert second.payloads(Opcode.IDENTIFY) == []
    assert second.payloads(Opcode.RESUME) == [
        {"token": "fake-token", "session_id": "session-0", "seq": 2}
    ]
    assert third.payloads(Opcode.RESUME)[0]["seq"] >= 4
    # The session has its own address, but speaks the same language.
    assert (first.path, second.path) == ("/", "/resume/")
    assert third.path == "/resume/"
    assert first.query == second.query
    assert "The network cut it" in log.text


async def test_a_heartbeat_without_answer_reconnects(discord, log):
    discord.heartbeat_interval = 0.1
    discord.answers_heartbeats = False
    async with asyncio.timeout(8), connect(discord, compress=False):
        # Events are no answer. They also can make aiohttp close with
        # 1000, but not each time, so this looks at four losses.
        while len(discord.connections) < 5:
            await discord.send("MESSAGE_CREATE", message("noise"))
            await asyncio.sleep(0.001)
        discord.answers_heartbeats = True
        await fake_discord.until(lambda: discord.connection.received)

    *silent, _ = discord.connections
    assert [connection.close_code for connection in silent] == [4000] * 4
    assert len(discord.sessions) == 1
    assert "did not answer a heartbeat" in log.text


async def test_heartbeats_come_as_often_as_hello_says(discord):
    discord.heartbeat_interval = 0.1
    clock = asyncio.get_running_loop()
    times = []
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        for _ in range(8):
            await fake_discord.until(
                lambda: (
                    len(discord.connection.payloads(Opcode.HEARTBEAT))
                    > len(times)
                )
            )
            times.append(clock.time())

    # A busy computer makes some gaps longer, but not all of them.
    gaps = [after - before for before, after in itertools.pairwise(times)]
    assert min(gaps) <= 0.12
    assert sum(gaps) / len(gaps) >= 0.09


async def test_the_first_heartbeat_comes_at_a_random_moment(
    discord, monkeypatch
):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await fake_discord.until(
            lambda: discord.connection.payloads(Opcode.HEARTBEAT)
        )


async def test_a_heartbeat_carries_the_newest_number(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("MESSAGE_CREATE", message("hi"))
        await take(client, 2)
        before = len(discord.connection.payloads(Opcode.HEARTBEAT))
        await discord.connection.send(Opcode.HEARTBEAT)  # Discord asks.
        await fake_discord.until(
            lambda: len(discord.connection.payloads(Opcode.HEARTBEAT)) > before
        )

    assert discord.connection.payloads(Opcode.HEARTBEAT)[-1] == 2


async def test_a_null_number_does_not_erase_the_last_one(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.send(Opcode.DISPATCH, None, name="STRANGE")
        await anext(client)
        discord.connection.drop()
        await anext(client)

    assert discord.connection.payloads(Opcode.RESUME)[0]["seq"] == 1


async def test_opcode_7_resumes(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.send(Opcode.RECONNECT)
        assert await take(client, 1) == ["Resumed"]

    assert discord.connections[0].close_code == 4000
    assert "asked for a new one" in log.text
    assert "WARNING" in log.text  # It lived for a moment only.


async def test_a_loss_after_a_long_life_is_normal(discord, monkeypatch, log):
    monkeypatch.setattr(
        limits, "Backoff", functools.partial(limits.Backoff, forgive=0.1)
    )
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await asyncio.sleep(0.15)  # This is the long life.
        await discord.connection.send(Opcode.RECONNECT)
        assert await take(client, 1) == ["Resumed"]

    assert "Connecting again now" in log.text
    assert "WARNING" not in log.text


async def test_opcode_7_may_come_before_hello(discord):
    discord.is_silent = True
    async with asyncio.timeout(8), connect(discord) as client:
        await fake_discord.until(lambda: discord.connections)
        discord.is_silent = False
        await discord.connection.send(Opcode.RECONNECT)
        assert await take(client, 1) == ["Ready"]

    assert discord.connections[0].close_code == 4000


@pytest.mark.parametrize("may_resume", [True, False])
async def test_opcode_9_waits_and_starts_again(
    discord, may_resume, monkeypatch
):
    monkeypatch.setattr(random, "uniform", lambda low, high: low)
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        loop = asyncio.get_running_loop()
        started = loop.time()
        await discord.connection.send(Opcode.INVALID_SESSION, may_resume)
        assert await take(client, 1) == ["Resumed" if may_resume else "Ready"]

    old, new = discord.connections
    assert old.close_code == 4000
    assert new.opened_at - started >= 1 - 2 * fake_discord.TICK
    assert len(new.payloads(Opcode.RESUME)) == may_resume
    assert new.path == ("/resume/" if may_resume else "/")


async def test_an_old_session_is_replaced(discord, monkeypatch):
    monkeypatch.setattr(random, "uniform", lambda low, high: low)
    async with asyncio.timeout(15), connect(discord) as client:
        await anext(client)
        discord.session.is_over = True
        discord.connection.drop()
        assert await take(client, 1) == ["Ready"]

    _, resume, identify = discord.connections
    assert len(resume.payloads(Opcode.RESUME)) == 1
    assert len(identify.payloads(Opcode.IDENTIFY)) == 1
    assert identify.path == "/"


@pytest.mark.parametrize("code", [4007, 4009])
async def test_some_codes_start_a_new_session(discord, code):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.close(code)
        assert await take(client, 1) == ["Ready"]

    assert len(discord.sessions) == 2


@pytest.mark.parametrize("code", [1000, 4000, 4003, 4008])
async def test_other_codes_resume(discord, code, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.close(code, "Because")
        assert await take(client, 1) == ["Resumed"]

    # aiohttp alone would answer with 1000, which ends the session.
    assert discord.connections[0].close_code == 4000
    assert f"closed it with code {code} (Because)" in log.text


async def test_discords_goodbye_gets_one_answer():
    heard = []

    async def answer(request: web.Request) -> web.WebSocketResponse:
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        # aiohttp stops at the first goodbye, so this reads the bytes.
        line, reader = request.transport, asyncio.StreamReader()
        line.set_protocol(asyncio.StreamReaderProtocol(reader))
        line.write(b"\x88\x02" + (4000).to_bytes(2))
        heard.append(await reader.read())
        line.set_protocol(request.protocol)
        line.close()
        return socket

    async with asyncio.timeout(5), serve(answer) as url, connect_to(url):
        await fake_discord.until(lambda: heard)

    # The kind, the length, four bytes of the mask, and the hidden code.
    kind, _, *mask, high, low = heard[0]
    assert kind == 0x88
    assert bytes([high ^ mask[0], low ^ mask[1]]) == (4000).to_bytes(2)


@pytest.mark.parametrize("code", [4004, 4010, 4011, 4012, 4013, 4014])
async def test_final_codes_raise_in_the_loop(discord, code, log):
    if code == 4004:
        client = connect(discord)
        discord.token = "another-token"
    else:
        client = connect(discord)
        discord.refusal = code

    async with asyncio.timeout(5), client:
        for _ in range(2):  # Asking again must not wait forever.
            with pytest.raises(errors.GatewayClosedError) as caught:
                async for _ in client:
                    pass
        with pytest.raises(errors.GatewayClosedError):
            await client.update_voice_state(1, 2)

    assert caught.value.code == code
    assert len(discord.connections) == 1
    assert f"Discord closed the gateway with {code}" in log.text


async def test_events_before_a_final_code_still_arrive(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await discord.send("MESSAGE_CREATE", message("last"))
        await discord.connection.close(4004)
        await fake_discord.until(lambda: discord.connection.close_code)

        assert await take(client, 2) == ["Ready", "last"]
        with pytest.raises(errors.GatewayClosedError):
            await anext(client)


async def test_repeated_failures_wait_longer_each_time(discord):
    # This server is friendly at first, so HELLO proves nothing.
    discord.refusal = 4000
    async with asyncio.timeout(5), connect(discord):
        await fake_discord.until(lambda: len(discord.connections) == 6)

    times = [connection.opened_at for connection in discord.connections]
    waits = [after - before for before, after in itertools.pairwise(times)]
    assert waits == sorted(waits)
    assert waits[0] >= 0.75 * 0.05 - 2 * fake_discord.TICK
    assert waits[4] >= 0.75 * 0.05 * 2**4


@pytest.mark.parametrize("url", ["ws://127.0.0.1:1", "wss://..", "ws://[]@"])
async def test_a_dead_session_address_falls_back_to_the_first(discord, url):
    discord.ready = {"resume_gateway_url": url}
    async with asyncio.timeout(8), connect(discord) as client:
        await anext(client)
        discord.connection.drop()
        assert await take(client, 1) == ["Resumed"]

    assert discord.connection.path == "/"
    assert len(discord.sessions) == 1


async def test_a_session_without_an_address_resumes(discord):
    discord.ready = {"resume_gateway_url": None}
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        discord.connection.drop()
        assert await take(client, 1) == ["Resumed"]


# Broken servers


async def test_a_bot_without_network_waits_for_it(log):
    # Windows needs two seconds to see that nobody listens.
    async with asyncio.timeout(25), connect_to("ws://127.0.0.1:1"):
        # Leaving in the middle of the next wait must work too.
        await fake_discord.until(
            lambda: log.text.count("Could not connect") == 4, seconds=20
        )

    assert "Cannot connect to host 127.0.0.1:1" in log.text


async def test_a_refused_handshake_is_tried_again(log):
    calls = []

    async def answer(request: web.Request) -> web.Response:
        calls.append(request)
        return web.Response(status=503)

    async with asyncio.timeout(5), serve(answer) as url, connect_to(url):
        await fake_discord.until(lambda: len(calls) == 3)

    assert "Could not connect" in log.text
    assert "503" in log.text


async def test_a_redirect_is_not_followed(discord, log):
    # The other server would get the token.
    calls = []

    async def answer(request: web.Request) -> web.Response:
        calls.append(request)
        there = discord.url.replace("ws://", "http://")
        moved = web.StreamResponse(status=302, headers={"Location": there})
        await moved.prepare(request)
        # The rest never comes, so only the client can end this.
        await asyncio.Event().wait()
        return moved

    async with asyncio.timeout(5), serve(answer) as url, connect_to(url):
        await fake_discord.until(lambda: len(calls) == 3)

    assert discord.connections == []
    assert "Could not connect to Discord. The server points to" in log.text
    assert "(status 302)" in log.text


@pytest.mark.parametrize(
    "last_words",
    [
        (b"", aiohttp.WSMsgType.PING),
        (b'{"op": 1}', aiohttp.WSMsgType.TEXT),
    ],
    ids=["ping", "heartbeat"],
)
async def test_an_answer_on_a_dead_line_is_a_lost_connection(last_words, log):
    calls = []

    async def answer(request: web.Request) -> web.WebSocketResponse:
        calls.append(request)
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        await socket.send_frame(*last_words)
        request.transport.close()
        return socket

    async with asyncio.timeout(5), serve(answer) as url, connect_to(url):
        await fake_discord.until(lambda: len(calls) == 3)

    assert "The network cut it" in log.text


async def test_a_server_that_never_says_hello_is_given_up(
    discord, monkeypatch, log
):
    monkeypatch.setattr("phobos.gateway.connection._HELLO_SECONDS", 0.1)
    discord.is_silent = True
    async with asyncio.timeout(8), connect(discord) as client:
        await fake_discord.until(lambda: discord.connections)
        discord.is_silent = False
        assert await take(client, 1) == ["Ready"]

    assert discord.connections[0].close_code == 4000
    assert "did not say HELLO" in log.text


async def test_a_server_that_never_answers_is_given_up(monkeypatch, log):
    monkeypatch.setattr("phobos.gateway.sockets._OPEN_SECONDS", 0.1)
    calls = []

    async def listen(reader, writer) -> None:
        calls.append(await reader.read())  # Until the client gives up.
        writer.close()

    server = await asyncio.start_server(listen, "127.0.0.1", 0)
    host, port = server.sockets[0].getsockname()
    async with server, connect_to(f"ws://{host}:{port}"):
        await fake_discord.until(lambda: len(calls) == 2)

    assert "Nobody answered" in log.text


@pytest.mark.parametrize(
    "text",
    [
        b"{private",
        b"[]",
        b'{"op": "private"}',
        b'{"op": 0, "s": "private"}',
        b'{"op": 10, "d": {"heartbeat_interval": 0}}',
        b'{"op": 0, "d": ' + b"[" * 100_000,
    ],
    ids=["cut", "list", "op", "s", "hello", "deep"],
)
async def test_a_broken_frame_is_a_lost_connection(discord, text, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.send_text(text)
        assert await take(client, 1) == ["Resumed"]

    assert discord.connections[0].close_code == 4000
    assert "unreadable" in log.text
    assert "private" not in log.text


async def test_a_broken_piece_is_a_lost_connection(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.send_bytes(b"private\x00\x00\xff\xff")
        assert await take(client, 1) == ["Resumed"]
        # The next connection has a fresh memory.
        await discord.send("MESSAGE_CREATE", message("hi"))
        assert await take(client, 1) == ["hi"]

    assert "broken data" in log.text


async def test_a_broken_web_socket_is_a_lost_connection(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection._socket.send_frame(b"", 5)  # No such kind.
        assert await take(client, 1) == ["Resumed"]

    assert "The data was broken" in log.text


async def test_a_broken_ready_is_a_lost_connection(discord, log):
    discord.ready = {"user": "private"}
    async with asyncio.timeout(5), connect(discord) as client:
        await fake_discord.until(lambda: discord.sessions)
        discord.ready = {}
        assert await take(client, 1) == ["Ready"]

    assert len(discord.sessions) == 2
    assert "not a valid Ready" in log.text
    assert "private" not in log.text


async def test_a_broken_resumed_is_a_lost_connection(discord, log):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        discord.is_silent = True
        discord.connection.drop()
        await fake_discord.until(lambda: len(discord.connections) == 2)
        discord.is_silent = False
        await discord.connection.send(
            Opcode.DISPATCH, ["private"], name="RESUMED"
        )
        assert await take(client, 1) == ["Resumed"]

    assert discord.connections[1].close_code == 4000
    assert "not a valid Resumed" in log.text
    assert "private" not in log.text


# Sending


async def test_voice_requests_have_the_right_shape(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await client.update_voice_state(1, models.Snowflake(2), self_deaf=True)
        await client.update_voice_state(1, None)
        await fake_discord.until(
            lambda: (
                discord.connections
                and len(discord.connection.payloads(Opcode.UPDATE_VOICE_STATE))
                == 2
            )
        )

    join, leave = discord.connection.payloads(Opcode.UPDATE_VOICE_STATE)
    assert join == {
        "guild_id": "1",
        "channel_id": "2",
        "self_mute": False,
        "self_deaf": True,
    }
    assert leave == join | {"channel_id": None, "self_deaf": False}


def asked(discord) -> list[int]:
    """Returns the servers of all voice requests, in order."""
    return [
        int(payload["guild_id"])
        for connection in discord.connections
        for payload in connection.payloads(Opcode.UPDATE_VOICE_STATE)
    ]


async def test_requests_wait_until_discord_accepts_the_client(discord):
    discord.is_silent = True
    async with asyncio.timeout(5), connect(discord) as client:
        await client.update_voice_state(1, 2)
        await fake_discord.until(lambda: discord.connections)
        line = discord.connection
        await line.send(Opcode.HELLO, {"heartbeat_interval": 45_000})
        await fake_discord.until(lambda: line.payloads(Opcode.IDENTIFY))
        await meet(discord)
        assert asked(discord) == []

        await line.send(Opcode.DISPATCH, READY, sequence=1, name="READY")
        await fake_discord.until(lambda: asked(discord) == [1])
        line.drop()


async def test_requests_wait_until_the_client_is_back(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.close(4000)
        await fake_discord.until(lambda: discord.connection.close_code)
        for number in range(5):
            await client.update_voice_state(number, 1)
        await fake_discord.until(lambda: len(asked(discord)) == 5)

    assert asked(discord) == [0, 1, 2, 3, 4]
    opcodes = [frame.opcode for frame in discord.connections[1].received]
    assert opcodes[0] == Opcode.RESUME


async def test_at_most_110_messages_go_out_and_heartbeats_go_on(discord):
    discord.heartbeat_interval = 0.1
    async with asyncio.timeout(10), connect(discord) as client:
        for number in range(130):
            await client.update_voice_state(number, 1)
        await fake_discord.until(lambda: len(asked(discord)) >= 109)
        first = discord.connection
        beats = len(first.payloads(Opcode.HEARTBEAT))
        await fake_discord.until(
            lambda: len(first.payloads(Opcode.HEARTBEAT)) >= beats + 5
        )
        # IDENTIFY is the first of the 110.
        assert asked(discord) == list(range(109))

        # Each connection has its own limit. The request that waited in
        # line when the connection ended is neither lost nor repeated.
        await first.close(4000)
        await fake_discord.until(lambda: len(asked(discord)) == 130)
        assert asked(discord) == list(range(130))


async def test_sending_goes_on_as_soon_as_the_limit_allows(
    discord, monkeypatch
):
    small = functools.partial(limits.SendLimiter, most=5, seconds=0.2)
    monkeypatch.setattr(limits, "SendLimiter", small)
    clock = asyncio.get_running_loop()
    async with asyncio.timeout(5), connect(discord) as client:
        started = clock.time()
        for number in range(14):  # IDENTIFY makes it three times five.
            await client.update_voice_state(number, 1)
        await fake_discord.until(lambda: len(asked(discord)) == 14)
        assert clock.time() - started >= 2 * (0.2 - 2 * fake_discord.TICK)

    assert asked(discord) == list(range(14))
    assert len(discord.connections) == 1


# Taking turns


async def test_the_hook_runs_before_each_new_session_only(discord):
    calls = []

    async def turn() -> None:
        calls.append(len(discord.sessions))

    async with (
        asyncio.timeout(8),
        connect(discord, before_identify=turn) as client,
    ):
        assert await take(client, 1) == ["Ready"]
        discord.connection.drop()
        assert await take(client, 1) == ["Resumed"]
        await discord.connection.close(4009)
        assert await take(client, 1) == ["Ready"]

    assert calls == [0, 1]


async def test_a_long_wait_for_the_turn_keeps_the_connection(discord):
    discord.heartbeat_interval = 0.1
    turn = asyncio.Event()
    async with (
        asyncio.timeout(5),
        connect(discord, before_identify=turn.wait) as client,
    ):
        await fake_discord.until(
            lambda: (
                discord.connections
                and len(discord.connection.payloads(Opcode.HEARTBEAT)) >= 5
            )
        )
        assert discord.connection.payloads(Opcode.HEARTBEAT) == [None] * 5
        assert not discord.connection.payloads(Opcode.IDENTIFY)
        turn.set()
        assert await take(client, 1) == ["Ready"]

    assert len(discord.connections) == 1


async def test_waiting_for_the_turn_is_no_sign_of_success(
    discord, monkeypatch, log
):
    monkeypatch.setattr(
        limits, "Backoff", functools.partial(limits.Backoff, forgive=0.1)
    )
    discord.refusal = 4000
    turn = functools.partial(asyncio.sleep, 0.12)
    async with asyncio.timeout(5), connect(discord, before_identify=turn):
        await fake_discord.until(lambda: len(discord.connections) == 4)

    losses = [line for line in log.records if "Connecting again" in line.msg]
    assert [line.levelname for line in losses] == ["WARNING"] * 3


async def test_an_error_in_the_hook_reaches_the_loop(discord, log):
    async def turn() -> None:
        raise ZeroDivisionError

    async with (
        asyncio.timeout(5),
        connect(discord, before_identify=turn) as client,
    ):
        with pytest.raises(ZeroDivisionError):
            await anext(client)
        with pytest.raises(ZeroDivisionError):
            await client.update_voice_state(1, 2)

    # The error has no text, so the log needs more than that.
    assert "ZeroDivisionError" in log.text
    assert len(discord.connections) == 1


async def test_a_cancelled_hook_is_tried_again(discord, log):
    calls = []

    async def turn() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise asyncio.CancelledError

    async with (
        asyncio.timeout(5),
        connect(discord, before_identify=turn) as client,
    ):
        assert await take(client, 1) == ["Ready"]

    assert "`before_identify` was cancelled" in log.text
