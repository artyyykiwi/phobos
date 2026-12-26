"""Discord's events reach a bot through its web server."""

import asyncio
import json
import logging

import pytest

import fake_discord
from fake_discord import senders
from phobos import endpoint
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos.endpoint import base as endpoint_base

NOW = "1798281600"
SECRET = "something private"
ADA = {"id": "100", "username": SECRET}
AUTHORIZED = {"user": ADA, "scopes": ["applications.commands"]}


@pytest.fixture
def discord() -> fake_discord.FakeSender:
    return fake_discord.FakeSender()


@pytest.fixture(autouse=True)
def log(caplog) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.DEBUG)
    return caplog


class Handler:
    """Writes down what it gets, and can wait."""

    def __init__(self) -> None:
        self.started: list[events.Event] = []
        self.ended: list[str] = []
        self.may_end = asyncio.Event()

    async def fast(self, event: events.Event) -> None:
        self.started.append(event)

    async def slow(self, event: events.Event) -> None:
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


async def send(
    door: endpoint.WebhookEventEndpoint,
    discord: fake_discord.FakeSender,
    event: object,
) -> tuple[int, bytes]:
    """Signs an event, and hands it over the way a web server does."""
    body = event if isinstance(event, bytes) else json.dumps(event).encode()
    return await door.handle(body, discord.sign(body, NOW), NOW)


def lines(log: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    return [
        (record.levelno, record.getMessage())
        for record in log.records
        if record.name.startswith("phobos.")
    ]


async def test_an_event_is_accepted_and_reaches_the_handler(
    discord, handler, log
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        event = senders.wrap("APPLICATION_AUTHORIZED", AUTHORIZED)
        assert await send(door, discord, event) == (204, b"")

    (event,) = handler.started
    assert isinstance(event, events.ApplicationAuthorized)
    assert event.scopes == (models.OAuth2Scope.APPLICATIONS_COMMANDS,)
    assert not lines(log)


async def test_a_ping_is_answered_and_never_reaches_the_handler(
    discord, handler, log
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        assert await send(door, discord, senders.EVENT_PING) == (204, b"")

    assert not handler.started
    assert not lines(log)


async def test_only_what_discord_signed_comes_in(discord, handler) -> None:
    door = endpoint.WebhookEventEndpoint(discord.public_key, handler.fast)
    event = senders.wrap("APPLICATION_AUTHORIZED", AUTHORIZED)
    body = json.dumps(event).encode()

    stranger = fake_discord.FakeSender()
    assert await send(door, stranger, event) == (401, b"")
    assert await door.handle(body, None, None) == (401, b"")
    assert await door.handle(b"no json", "ab" * 64, NOW) == (401, b"")

    async with door:
        pass
    assert not handler.started


async def test_a_dispatcher_gives_an_event_to_each_of_its_handlers(
    discord,
) -> None:
    heard = []
    dispatcher = listeners.Dispatcher()

    @dispatcher.listen(events.EntitlementEvent)
    async def bought(event: events.EntitlementEvent) -> None:
        heard.append(event.sku_id)

    @dispatcher.listen(events.Event)
    async def everything(event: events.Event) -> None:
        heard.append(type(event).__name__)

    async with endpoint.WebhookEventEndpoint(
        discord.public_key, dispatcher
    ) as door:
        data = {"id": "1", "sku_id": "2", "application_id": "9", "type": 8}
        event = senders.wrap("ENTITLEMENT_CREATE", data)
        assert await send(door, discord, event) == (204, b"")
    await dispatcher.finish()

    assert sorted(heard, key=str) == [2, "EntitlementCreate"]


@pytest.mark.parametrize(
    ("dispatch", "text"),
    [
        (Handler.fast, r"Own\.dispatch: nobody waits for it"),
        (lambda self: None, r"Own\.dispatch: it takes too few values"),
        (lambda self, event, more: None, "asks for 'more'"),
    ],
)
def test_a_dispatcher_that_would_lose_every_event_is_refused(
    discord, dispatch, text
) -> None:
    dispatcher = type("Own", (), {"dispatch": dispatch})()

    with pytest.raises(errors.SignatureError, match=text):
        endpoint.WebhookEventEndpoint(discord.public_key, dispatcher)


async def test_a_type_from_the_future_brings_its_event_too(
    discord, handler
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        event = senders.wrap("APPLICATION_AUTHORIZED", AUTHORIZED)
        assert await send(door, discord, event | {"type": 7}) == (204, b"")

    assert len(handler.started) == 1


async def test_an_event_from_the_future_is_accepted_too(
    discord, handler, log
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        # Discord does not say what is in the first one.
        for name, data in (("QUEST_USER_ENROLLMENT", None), ("NEW", {"a": 1})):
            event = senders.wrap(name, data)
            assert await send(door, discord, event) == (204, b"")

    first, second = handler.started
    assert first == events.UnknownEvent(
        name="QUEST_USER_ENROLLMENT", data=b"{}"
    )
    assert isinstance(second, events.UnknownEvent)
    assert json.loads(second.data) == {"a": 1}
    assert not lines(log)


@pytest.mark.parametrize("data", [None, {}, {"user": SECRET}, [SECRET]])
async def test_a_broken_event_does_not_come_again_and_again(
    discord, handler, log, data
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        event = senders.wrap("APPLICATION_AUTHORIZED", data)
        # Another answer would make Discord repeat it, and in the end it
        # would stop sending all events.
        assert await send(door, discord, event) == (204, b"")

    assert not handler.started
    ((level, line),) = lines(log)
    assert level == logging.ERROR
    assert "not a valid ApplicationAuthorized" in line
    assert SECRET not in log.text


@pytest.mark.parametrize(
    ("wrong", "text"),
    [
        (b"", "cannot read"),
        (b"[]", "cannot read"),
        ({"version": 1}, "cannot read"),
        ({"type": SECRET}, "cannot read"),
        ({"type": 1, "event": {"data": SECRET}}, "cannot read"),
        # An interaction starts with the number that an event has here.
        ({"type": 1}, "it needs InteractionEndpoint"),
        ({"type": 1, "id": "1", "token": SECRET}, "InteractionEndpoint"),
        ({"type": 2, "id": "1", "token": SECRET}, "InteractionEndpoint"),
    ],
)
async def test_what_is_no_event_is_refused_and_logged(
    discord, handler, log, wrong, text
) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.fast
    ) as door:
        # So the developer portal does not take the wrong address.
        assert await send(door, discord, wrong) == (400, b"")

    assert not handler.started
    ((level, line),) = lines(log)
    assert level == logging.ERROR
    assert text in line
    assert SECRET not in log.text


async def test_the_other_address_does_not_take_events(
    discord, handler, log
) -> None:
    async with endpoint.InteractionEndpoint(
        discord.public_key, handler.fast
    ) as door:
        for event in (senders.EVENT_PING, senders.wrap("NEW", {})):
            status, _ = await send(door, discord, event)
            assert status != 204

    assert not handler.started


async def test_discord_never_waits_for_a_handler(discord, handler) -> None:
    async with endpoint.WebhookEventEndpoint(
        discord.public_key, handler.slow
    ) as door:
        event = senders.wrap("APPLICATION_DEAUTHORIZED", {"user": ADA})
        for _ in range(3):
            assert await send(door, discord, event) == (204, b"")
        await fake_discord.until(lambda: len(handler.started) == 3)
        assert not handler.ended

        handler.may_end.set()

    # Leaving the block has waited for them.
    assert handler.ended == ["done"] * 3


async def test_what_takes_too_long_is_cancelled_and_in_the_log(
    discord, handler, log, monkeypatch
) -> None:
    monkeypatch.setattr(endpoint_base, "PATIENCE", 0.05)
    async with (
        asyncio.timeout(5),
        endpoint.WebhookEventEndpoint(
            discord.public_key, handler.slow
        ) as door,
    ):
        event = senders.wrap("APPLICATION_DEAUTHORIZED", {"user": ADA})
        await send(door, discord, event)

    assert handler.ended == ["cancelled"]
    ((level, line),) = lines(log)
    assert level == logging.WARNING
    assert "a webhook event was cancelled, so its work may not be" in line
    assert "WebhookEventEndpoint(...)" in line


async def test_an_error_of_the_handler_is_in_the_log_and_nowhere_else(
    discord, log
) -> None:
    async def fail(event: events.Event) -> None:
        raise LookupError("no such shop")

    async with endpoint.WebhookEventEndpoint(discord.public_key, fail) as door:
        event = senders.wrap("APPLICATION_DEAUTHORIZED", {"user": ADA})
        assert await send(door, discord, event) == (204, b"")

    ((level, line),) = lines(log)
    assert level == logging.ERROR
    assert line == "The handler of a webhook event failed"
    assert "no such shop" in log.text
    assert SECRET not in log.text


def test_a_handler_that_could_not_work_is_refused_at_the_start(
    discord,
) -> None:
    async def forgetful() -> None: ...

    for wrong, text in (
        (forgetful, "takes too few values"),
        (print, "async def"),
        (listeners.Dispatcher, "async def"),
        (None, "async def"),
    ):
        with pytest.raises(errors.SignatureError, match=text):
            endpoint.WebhookEventEndpoint(discord.public_key, wrong)
