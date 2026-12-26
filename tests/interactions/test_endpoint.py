"""The endpoint believes only Discord, and loses nothing of it."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import functools
import gc
import json
import logging
import os
import subprocess
import sys
import time
from typing import Any, override

from aiohttp import web
import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import commands
from phobos import components
from phobos import endpoint
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful
from phobos.endpoint import base as endpoint_base

TOKEN = "a-token-that-nobody-may-see"
SECRET = "something private"
NOW = "1798281600"


@pytest.fixture
def discord() -> fake_discord.FakeSender:
    return fake_discord.FakeSender()


class Log:
    """What Phobos wrote, without the lines of asyncio itself."""

    def __init__(self, caplog: pytest.LogCaptureFixture) -> None:
        self._caplog = caplog

    @property
    def lines(self) -> list[tuple[int, str]]:
        """The level and the text of each line."""
        return [
            (record.levelno, record.message)
            for record in self._caplog.records
            if record.name.startswith("phobos.")
        ]

    @property
    def text(self) -> str:
        """Everything, with every traceback."""
        return self._caplog.text


@pytest.fixture(autouse=True)
def log(caplog) -> Log:
    caplog.set_level(logging.DEBUG)
    return Log(caplog)


def used(**changes: object) -> dict[str, Any]:
    """Returns what Discord sends when someone uses `/roll`."""
    return {
        "id": "1",
        "application_id": "2",
        "type": 2,
        "token": TOKEN,
        "data": {"id": "3", "name": "roll", "type": 1},
        "user": {"id": "4", "username": SECRET},
    } | changes


async def send(
    door: endpoint.InteractionEndpoint,
    discord: fake_discord.FakeSender,
    event: object,
) -> tuple[int, bytes]:
    """Signs an event, and hands it over the way a web server does."""
    body = event if isinstance(event, bytes) else json.dumps(event).encode()
    return await door.handle(body, discord.sign(body, NOW), NOW)


class Handler:
    """Writes down what it gets, and can wait."""

    def __init__(self) -> None:
        self.started: list[events.InteractionCreate] = []
        self.ended: list[str] = []
        self.may_end = asyncio.Event()

    async def fast(self, event: events.InteractionCreate) -> None:
        self.started.append(event)

    async def slow(self, event: events.InteractionCreate) -> None:
        self.started.append(event)
        try:
            await self.may_end.wait()
        except asyncio.CancelledError:
            self.ended.append("cancelled")
            raise
        self.ended.append("done")


@pytest.fixture
def handler() -> Handler:
    return Handler()


@contextlib.asynccontextmanager
async def serve(door: endpoint.InteractionEndpoint) -> AsyncIterator[str]:
    """Runs a web server with one address, and returns the address."""

    async def receive(request: web.Request) -> web.Response:
        status, body = await door.handle(
            await request.read(),
            request.headers.get("X-Signature-Ed25519", ""),
            request.headers.get("X-Signature-Timestamp", ""),
        )
        return web.Response(
            status=status, body=body, content_type="application/json"
        )

    app = web.Application()
    app.router.add_post("/", receive)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        yield f"http://127.0.0.1:{runner.addresses[0][1]}/"
    finally:
        await runner.cleanup()


# What Discord does, over a real connection.


class Roll(commands.Command):
    """Answers at once, or only when the test allows it."""

    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many sides")
    may_answer: asyncio.Event

    @override
    async def run(self, context: interactions.Context) -> None:
        await self.may_answer.wait()
        await context.respond(f"You rolled {self.sides}", private=True)


async def test_a_wrong_signature_is_refused_and_a_right_one_is_answered(
    discord,
) -> None:
    roll = Roll()
    roll.may_answer = asyncio.Event()
    async with (
        fake_discord.FakeREST() as api,
        restful.RESTClient(fake_rest.TOKEN, url=api.url) as rest,
    ):
        registry = commands.CommandRegistry(rest)
        registry.add(roll)
        await rest.set_commands(9, registry.payload())
        ada = fake_discord.FakePerson(api)
        async with (
            endpoint.InteractionEndpoint(
                discord.public_key, registry.handle
            ) as door,
            serve(door) as url,
        ):
            assert await discord.accepts(url)

            event = ada.use("roll", sides=6)
            refused = await discord.send(url, event, signature="ab" * 64)
            assert (refused.status, refused.body) == (401, b"")

            # The web request ends, although the command still works.
            taken = await discord.send(url, event)
            assert (taken.status, taken.body) == (202, b"")
            assert not api.answers

            roll.may_answer.set()
            await fake_discord.until(lambda: api.answers)

    assert ada.answer["message"]["content"] == "You rolled 6"
    assert not api.public


async def test_commands_and_buttons_share_one_endpoint(discord) -> None:
    @components.button("again", "Again", components.Empty)
    async def again(
        context: interactions.Context, state: components.Empty
    ) -> None:
        await context.update("Again")

    @commands.command()
    async def ask(context: interactions.Context) -> None:
        """Ask."""
        row = layouts.row(again.build(components.Empty()))
        await context.respond("Once", components=[row])

    async with (
        fake_discord.FakeREST() as api,
        restful.RESTClient(fake_rest.TOKEN, url=api.url) as rest,
    ):
        slash = commands.CommandRegistry(rest)
        slash.add(ask)
        clicks = components.ComponentRegistry(rest)
        clicks.add(again)
        await rest.set_commands(9, slash.payload())
        ada = fake_discord.FakePerson(api)

        async def handle(event: events.InteractionCreate) -> None:
            await slash.handle(event)
            await clicks.handle(event)

        door = endpoint.InteractionEndpoint(discord.public_key, handle)
        async with door, serve(door) as url:
            await discord.send(url, ada.use("ask"))
            await fake_discord.until(lambda: api.answers)
            event = ada.press("Again", ada.answer["message"])
            await discord.send(url, event)
            await fake_discord.until(lambda: ada.tokens[-1] in api.answers)

    assert ada.answer["message"]["content"] == "Again"


# Who may come in.


BODY = json.dumps(used()).encode()


@pytest.mark.parametrize(
    "change",
    [
        {"signature": ""},
        {"signature": None},
        {"signature": "zz" * 64},
        {"signature": "ab" * 64},
        {"signature": "ab" * 63},
        {"signature": "ab" * 65},
        {"signature": "a" * 127},
        {"signature": "ab"},
        {"signature": "é" * 128},
        {"signature": "\udcff" * 128},
        {"signature": "٣" * 128},  # A digit, but not from 0 to 9.
        {"signature": "\n[CRITICAL] forged"},
        {"signature": "ab" * 500_000},
        {"timestamp": ""},
        {"timestamp": None},
        {"timestamp": NOW + "0"},
        {"timestamp": "é"},
        {"timestamp": "\udcff"},
        {"timestamp": "\n[CRITICAL] forged"},
        {"timestamp": f" {NOW}"},
        {"body": b""},
        {"body": BODY + b" "},
        {"body": BODY.replace(b"roll", b"boll")},
        {"body": b"\xff\x00"},
        {"body": b"{" * 100_000},
    ],
    ids=lambda change: ascii(change)[:40],
)
async def test_everything_that_discord_did_not_sign_is_refused(
    discord, handler, log, change
) -> None:
    door = endpoint.InteractionEndpoint(discord.public_key, handler.fast)
    request = {
        "body": BODY,
        "signature": discord.sign(BODY, NOW),
        "timestamp": NOW,
    }
    assert await door.handle(**request) == (202, b"")

    assert await door.handle(**(request | change)) == (401, b"")

    await fake_discord.until(lambda: handler.started)
    assert len(handler.started) == 1
    ((level, line),) = log.lines
    assert level == logging.INFO
    assert "public key" in line
    assert "changed the body" in line
    for shown in ("forged", TOKEN, SECRET, NOW, "abab", "\n"):
        assert shown not in line


async def test_the_key_of_another_application_opens_nothing(
    discord, handler
) -> None:
    door = endpoint.InteractionEndpoint(discord.public_key, handler.fast)

    answer = await send(door, fake_discord.FakeSender(), used())

    assert answer == (401, b"")
    assert not handler.started


async def test_the_signature_comes_before_the_first_look_at_the_body(
    discord, handler
) -> None:
    door = endpoint.InteractionEndpoint(discord.public_key, handler.fast)
    broken = b"no json"

    assert await door.handle(broken, "ab" * 64, NOW) == (401, b"")
    assert await send(door, discord, broken) == (400, b"")


async def test_a_wrong_clock_does_not_lose_everything(
    discord, handler
) -> None:
    door = endpoint.InteractionEndpoint(discord.public_key, handler.fast)

    for timestamp in ("1", str(int(time.time()) + 86_400)):
        signature = discord.sign(BODY, timestamp)
        assert await door.handle(BODY, signature, timestamp) == (202, b"")


@pytest.mark.parametrize(
    "key",
    [
        "",
        "ab" * 31,
        "ab" * 33,
        "zz" * 32,
        "é" * 64,
        "123456789012345678",
        "MTIz.a-bot-token.pasted-by-mistake",
        # One digit of a right key is wrong.
        "d8cde6a3c8c6e49d86af3191287b3ce255872be1fff6dc285bdb420c06a2c3c8",
        # Anyone can sign for this one.
        "01" + "00" * 31,
    ],
)
def test_a_wrong_public_key_says_where_the_right_one_is(handler, key) -> None:
    with pytest.raises(ValueError, match="public key") as caught:
        endpoint.InteractionEndpoint(key, handler.fast)

    text = str(caught.value)
    assert "General Information" in text
    assert "https://discord.com/developers/applications" in text
    # It may be a token.
    assert not key or key not in text


def test_the_key_from_discords_documentation_is_a_right_one(handler) -> None:
    key = "c8cde6a3c8c6e49d86af3191287b3ce255872be1fff6dc285bdb420c06a2c3c8"

    endpoint.InteractionEndpoint(key, handler.fast)
    endpoint.InteractionEndpoint(f"{key.upper()}\n", handler.fast)


# What is inside.


@pytest.mark.parametrize(
    "ping",
    [
        fake_discord.PING,
        used(type=1),
        {"type": 1, "id": None, "user": "nobody", "new": [{}]},
    ],
)
async def test_a_ping_is_answered_and_never_reaches_the_handler(
    discord, handler, log, ping
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.fast
    ) as door:
        status, body = await send(door, discord, ping)

    assert status == 200
    assert json.loads(body) == {"type": 1}
    assert not handler.started
    assert not log.lines


@pytest.mark.parametrize(
    "broken",
    [
        b"",
        b"null",
        b"7",
        b"[]",
        b"{}",
        b"{",
        b"\xff",
        b'{"type":1',
        b"[" * 100_000,
        {"type": None},
        {"type": SECRET},
        {"type": 2},
        used(token=None),
        used(id=SECRET),
        used(data=[SECRET]),
        used(user={"username": SECRET}),
        used(data={"options": [{"name": SECRET, "type": SECRET}]}),
        {name: value for name, value in used().items() if name != "token"},
    ],
    ids=lambda broken: ascii(broken)[:40],
)
async def test_what_phobos_cannot_read_is_refused_and_logged(
    discord, handler, log, broken
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.fast
    ) as door:
        answer = await send(door, discord, broken)

    assert answer == (400, b"")
    assert not handler.started
    ((level, line),) = log.lines
    assert level == logging.ERROR
    assert "cannot read" in line
    assert "not a valid Interaction" in line
    assert SECRET not in log.text
    assert TOKEN not in log.text


async def test_an_unknown_type_goes_to_the_handler_and_into_the_log(
    discord, handler, log
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.fast
    ) as door:
        answer = await send(door, discord, used(type=250))

    assert answer == (202, b"")
    assert [event.type for event in handler.started] == [250]
    ((level, line),) = log.lines
    assert level == logging.WARNING
    assert "250" in line
    assert SECRET not in log.text


@pytest.mark.parametrize("kind", [2, 3, 4, 5])
async def test_every_known_type_reaches_the_handler_in_silence(
    discord, handler, log, kind
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.fast
    ) as door:
        answer = await send(door, discord, used(type=kind))

    assert answer == (202, b"")
    (event,) = handler.started
    assert event.type is models.InteractionType(kind)
    assert event.token == models.Secret(TOKEN)
    assert not log.lines


# The work goes on after the web request.


async def test_a_slow_handler_does_not_hold_up_the_web_request(
    discord, handler
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.slow
    ) as door:
        for _ in range(3):
            assert await send(door, discord, used()) == (202, b"")
        await fake_discord.until(lambda: len(handler.started) == 3)
        assert not handler.ended

        handler.may_end.set()

    assert handler.ended == ["done"] * 3


async def test_python_does_not_forget_a_handler_that_waits(discord) -> None:
    ended = []

    async def wait(event: events.InteractionCreate) -> None:
        try:
            # Nothing outside knows this event, so nothing outside
            # keeps the task that waits for it.
            await asyncio.Event().wait()
        finally:
            ended.append(event.id)

    door = endpoint.InteractionEndpoint(discord.public_key, wait)
    await send(door, discord, used())
    await asyncio.sleep(0)
    gc.collect()

    assert not ended


async def test_an_error_in_the_handler_reaches_the_log_and_nothing_else(
    discord, log
) -> None:
    async def fail(event: events.InteractionCreate) -> None:
        raise LookupError("no such song")

    async with endpoint.InteractionEndpoint(discord.public_key, fail) as door:
        assert await send(door, discord, used()) == (202, b"")
        await fake_discord.until(lambda: log.lines)
        assert await send(door, discord, used()) == (202, b"")

    (level, line), _ = log.lines
    assert level == logging.ERROR
    assert "handler" in line
    assert "no such song" in log.text  # The traceback is there.
    assert SECRET not in log.text
    assert TOKEN not in log.text


async def test_waiting_for_a_cancelled_task_is_an_error_of_the_handler(
    discord, log
) -> None:
    async def fail(event: events.InteractionCreate) -> None:
        helper = asyncio.create_task(asyncio.Event().wait())
        asyncio.get_running_loop().call_soon(helper.cancel)
        await helper

    async with endpoint.InteractionEndpoint(discord.public_key, fail) as door:
        await send(door, discord, used())

    ((level, line),) = log.lines
    assert level == logging.ERROR
    assert "failed" in line
    assert "await helper" in log.text  # The traceback shows the place.
    assert SECRET not in log.text


class HandlerObject:
    """An object that is a handler itself."""

    async def __call__(self, event: events.InteractionCreate) -> None:
        """Does nothing."""

    def forgot_async(self, event: events.InteractionCreate) -> None:
        """Type checkers find this mistake, but not everyone has one."""


async def test_every_kind_of_async_function_can_be_a_handler(
    discord, handler
) -> None:
    for each in (
        HandlerObject(),
        handler.fast,
        functools.partial(handler.fast),
    ):
        endpoint.InteractionEndpoint(discord.public_key, each)


@pytest.mark.parametrize(
    "wrong",
    [HandlerObject().forgot_async, HandlerObject, print, None],
)
def test_a_handler_without_async_is_refused_at_the_start(
    discord, wrong
) -> None:
    with pytest.raises(errors.SignatureError, match="async def") as caught:
        endpoint.InteractionEndpoint(discord.public_key, wrong)

    # The text names what is wrong.
    assert getattr(wrong, "__qualname__", "None") in str(caught.value)


def test_a_handler_that_takes_no_event_is_refused_at_the_start(
    discord,
) -> None:
    async def forgetful() -> None: ...

    async def greedy(event, database) -> None: ...

    for wrong, text in ((forgetful, "too few values"), (greedy, "'database'")):
        with pytest.raises(errors.SignatureError, match=text) as caught:
            endpoint.InteractionEndpoint(discord.public_key, wrong)
        assert f"{wrong.__name__} cannot handle" in str(caught.value)
        assert f"It is in {__file__}, line " in str(caught.value)


# The end of the program.


async def test_leaving_the_block_waits_also_for_what_comes_meanwhile(
    discord, log
) -> None:
    started = []
    ended = []
    may_end = {1: asyncio.Event(), 2: asyncio.Event()}

    async def wait(event: events.InteractionCreate) -> None:
        started.append(event.id)
        await may_end[event.id].wait()
        ended.append(event.id)

    door = endpoint.InteractionEndpoint(discord.public_key, wait)

    async def leave() -> None:
        async with door:
            await send(door, discord, used(id="1"))

    leaving = asyncio.create_task(leave())
    await fake_discord.until(lambda: started == [1])
    await send(door, discord, used(id="2"))
    await fake_discord.until(lambda: started == [1, 2])

    may_end[1].set()
    await fake_discord.until(lambda: ended == [1])
    done, _ = await asyncio.wait([leaving], timeout=0.05)
    assert not done
    may_end[2].set()
    await leaving

    assert ended == [1, 2]
    assert not log.lines


async def test_leaving_the_block_cancels_what_takes_too_long(
    discord, handler, log, monkeypatch
) -> None:
    monkeypatch.setattr(endpoint_base, "PATIENCE", 0.05)
    async with asyncio.timeout(5):
        async with endpoint.InteractionEndpoint(
            discord.public_key, handler.slow
        ) as door:
            await send(door, discord, used())

    assert handler.ended == ["cancelled"]
    ((level, line),) = log.lines
    assert level == logging.WARNING
    assert "cancelled" in line
    assert SECRET not in log.text
    # Nothing failed, not even in asyncio.
    assert "Traceback" not in log.text


async def test_a_handler_that_hides_its_cancel_is_in_the_log(
    discord, log, monkeypatch
) -> None:
    monkeypatch.setattr(endpoint_base, "PATIENCE", 0.05)

    async def hide(event: events.InteractionCreate) -> None:
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.Event().wait()

    async with (
        asyncio.timeout(5),
        endpoint.InteractionEndpoint(discord.public_key, hide) as door,
    ):
        await send(door, discord, used())

    ((level, line),) = log.lines
    assert level == logging.WARNING
    assert "cancelled" in line


async def test_leaving_the_block_ends_when_a_handler_refuses_to_stop(
    discord, log, monkeypatch
) -> None:
    monkeypatch.setattr(endpoint_base, "PATIENCE", 0.05)
    may_end = asyncio.Event()
    ended = []

    async def stubborn(event: events.InteractionCreate) -> None:
        while not may_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await may_end.wait()
        ended.append(event)

    async with asyncio.timeout(5):
        async with endpoint.InteractionEndpoint(
            discord.public_key, stubborn
        ) as door:
            await send(door, discord, used())
    lines = log.lines
    too_early = list(ended)
    # Before any assertion, because nothing else can stop the handler.
    may_end.set()
    await fake_discord.until(lambda: ended)

    assert not too_early
    ((level, line),) = lines
    assert level == logging.ERROR
    assert "still run after the end" in line
    assert ": 1." in line


async def test_a_request_that_comes_too_late_is_in_the_log(
    discord, log, monkeypatch
) -> None:
    monkeypatch.setattr(endpoint_base, "PATIENCE", 0.05)
    may_end = asyncio.Event()
    ended = []

    async def wait(event: events.InteractionCreate) -> None:
        try:
            await may_end.wait()
        except asyncio.CancelledError:
            if event.id == 1:
                # The web server should be closed by now, but it is not.
                await send(door, discord, used(id="2"))
            raise
        ended.append(event.id)

    async with asyncio.timeout(5):
        async with endpoint.InteractionEndpoint(
            discord.public_key, wait
        ) as door:
            await send(door, discord, used(id="1"))

    assert [level for level, _ in log.lines] == [
        logging.WARNING,
        logging.ERROR,
    ]
    may_end.set()
    await fake_discord.until(lambda: ended == [2])


async def test_a_command_can_stop_the_web_server(discord, log) -> None:
    may_end = asyncio.Event()
    ended = []

    async def stop(event: events.InteractionCreate) -> None:
        if event.id == 1:
            await may_end.wait()
        else:
            # It waits for the others, but not for itself.
            await server.aclose()
        ended.append(event.id)

    async with contextlib.AsyncExitStack() as server:
        door = await server.enter_async_context(
            endpoint.InteractionEndpoint(discord.public_key, stop)
        )
        url = await server.enter_async_context(serve(door))
        assert (await discord.send(url, used(id="1"))).status == 202
        assert (await discord.send(url, used(id="2"))).status == 202
        may_end.set()
        await fake_discord.until(lambda: ended == [1, 2], seconds=2)

    assert not log.lines


@pytest.mark.parametrize("has_started", [True, False])
def test_without_a_block_the_log_says_what_was_lost(
    discord, log, has_started
) -> None:
    lost = []

    async def main() -> None:
        handler = Handler()
        lost.append(handler)
        door = endpoint.InteractionEndpoint(discord.public_key, handler.slow)
        assert await send(door, discord, used()) == (202, b"")
        if has_started:
            await fake_discord.until(lambda: handler.started)
        # `asyncio.run` does the same, but a little later.
        for task in asyncio.all_tasks() - {asyncio.current_task()}:
            task.cancel()

    asyncio.run(main())

    assert lost[0].ended == ["cancelled"] * has_started
    ((level, line),) = log.lines
    assert level == logging.WARNING
    assert "cancelled" in line
    assert "async with" in line


async def test_a_block_that_fails_shows_its_own_error(
    discord, handler
) -> None:
    with pytest.raises(LookupError):
        async with endpoint.InteractionEndpoint(
            discord.public_key, handler.fast
        ) as door:
            await send(door, discord, used())
            raise LookupError

    assert handler.started


# The package that comes with an extra.


def run(program: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", program],
        env=os.environ | {"PYTHONPATH": "src"},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_a_missing_package_names_the_extra_when_an_endpoint_is_made() -> None:
    result = run(
        "import sys; sys.modules['nacl'] = None\n"
        "from phobos import endpoint; print('loaded')\n"
        "endpoint.InteractionEndpoint('ab' * 32, print)"
    )

    assert result.stdout == "loaded\n"
    error = " ".join(result.stderr.split())
    assert "phobos.endpoint needs the package pynacl." in error
    assert "extra `http`" in error


def test_the_endpoint_loads_only_plain_data() -> None:
    result = run("import sys, phobos.endpoint; print(*sys.modules)")

    loaded = result.stdout.split()
    assert "nacl" not in loaded
    assert {
        name.split(".")[1] for name in loaded if name.startswith("phobos.")
    } == {
        *("callables", "endpoint", "errors", "events", "models"),
        "permissions",
    }
