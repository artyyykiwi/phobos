"""A bot says so when its intents leave out what the code waits for."""

import asyncio
import logging
from typing import Any

import pytest

import fake_discord
from phobos import bot
from phobos import cache
from phobos import errors
from phobos import events
from phobos import intents
from phobos import plugins

Wanted = intents.Intents
WITH_TEXT = intents.UNPRIVILEGED | Wanted.MESSAGE_CONTENT


def find_lines(caplog, text: str) -> list[str]:
    """Returns the lines of Phobos with a text in them."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith("phobos") and text in record.getMessage()
    ]


# Waiting for an event


async def test_nobody_waits_for_an_event_that_never_comes(room) -> None:
    app = room.make_bot()

    @app.listen
    async def add(event: events.GuildMemberAdd) -> None: ...

    with pytest.raises(errors.StartError) as listener:
        await app.check()
    (sentence,) = listener.value.problems
    with pytest.raises(ValueError, match="GuildMemberAdd") as waiting:
        await app.wait_for(events.GuildMemberAdd, seconds=5)
    with pytest.raises(ValueError, match="GuildMemberAdd") as stream:
        app.stream(events.GuildMemberAdd)

    assert str(waiting.value) == sentence.replace("add", "wait_for", 1)
    assert str(stream.value) == sentence.replace("add", "stream", 1)
    assert "intents.Intents.GUILD_MEMBERS" in sentence


@pytest.mark.parametrize(
    "kind", [events.MemberEvent, events.MessageEvent, bot.Started]
)
async def test_an_event_that_can_come_is_worth_the_waiting(room, kind) -> None:
    app = room.make_bot()

    with app.stream(kind):
        pass
    with pytest.raises(TimeoutError):
        await app.wait_for(kind, seconds=0.001)


async def test_what_is_no_event_still_has_its_own_error(room) -> None:
    app = room.make_bot()

    for wrong in ("message", bot.Bot, None):
        with pytest.raises(errors.ListenerError, match="no event class"):
            await app.wait_for(wrong, seconds=1)
        with (
            pytest.raises(errors.ListenerError, match="stream cannot hear"),
            app.stream(wrong),
        ):
            pass


async def test_nothing_is_no_listener(room) -> None:
    """A bot without a cache must not take `None` for its cache."""
    with pytest.raises(errors.ListenerError):
        room.make_bot().add_listener(None)


# The text of messages


@pytest.mark.parametrize(
    ("memory", "wanted", "is_warned"),
    [
        (cache.Cache(messages=5), intents.UNPRIVILEGED, True),
        (cache.Cache(messages=5), WITH_TEXT, False),
        (cache.Cache(), intents.UNPRIVILEGED, False),
        (None, intents.UNPRIVILEGED, False),
    ],
    ids=["no text", "text", "no messages", "none"],
)
async def test_a_cache_that_gets_no_text_is_a_warning(
    room, caplog, memory, wanted, is_warned
) -> None:
    by_setting = room.make_bot(cache=memory, intents=wanted)
    by_listener = room.make_bot(intents=wanted)
    if memory is not None:
        by_listener.add_listener(memory)

    for app in (by_setting, by_listener):
        caplog.clear()
        async with room.running(app):
            pass
        lines = find_lines(caplog, "MESSAGE_CONTENT")
        assert len(lines) == is_warned
        if is_warned:
            assert "the cache keeps" in lines[0]
            assert "Write intents=intents.UNPRIVILEGED | " in lines[0]


SECRET = "swordfish"


class Told:
    """A bot that hears messages, and what its log says about them."""

    def __init__(self, room, app: bot.Bot, caplog) -> None:
        self.app = app
        self.heard: list[object] = []
        self._room = room
        self._caplog = caplog
        self._ada = fake_discord.FakePerson(room.api)

    async def send(self, name: str = "MESSAGE_CREATE", **more: Any) -> int:
        """Sends a message, and returns how many lines there are now."""
        raw = self._ada.write("") | {"nonce": SECRET} | more
        waiting = asyncio.create_task(
            self.app.dispatcher.wait_for(events.TypingStart, seconds=5)
        )
        await asyncio.sleep(0)
        await self._room.discord.send(name, raw)
        await self._room.discord.send(
            "TYPING_START", {"user_id": "1", "channel_id": "5", "timestamp": 1}
        )
        await waiting
        return len(find_lines(self._caplog, "came without its text"))


def listen(app: bot.Bot, style: str) -> None:
    """Hears messages in one of the styles."""

    async def on_message(event) -> None: ...

    kind = events.MessageUpdate if style == "update" else events.MessageCreate
    if style == "group":
        kind = events.MessageEvent
    app.listen(kind)(on_message)


@pytest.mark.parametrize("style", ["function", "update", "group"])
async def test_the_first_message_without_text_is_in_the_log_once(
    room, caplog, style
) -> None:
    caplog.set_level(logging.INFO)
    app = room.make_bot(cache=cache.Cache(messages=5), prefix="!")
    listen(app, style)
    told = Told(room, app, caplog)
    name = "MESSAGE_UPDATE" if style == "update" else "MESSAGE_CREATE"

    async with room.running(app):
        assert await told.send(name) == 1
        assert await told.send(name) == 1

    (line,) = find_lines(caplog, "came without its text")
    assert "Write intents=intents.UNPRIVILEGED | " in line
    assert SECRET not in caplog.text


async def test_a_plugin_and_wait_for_count_too(room, caplog) -> None:
    caplog.set_level(logging.INFO)
    for way in ("plugin", "stream"):
        caplog.clear()
        app = room.make_bot()
        told = Told(room, app, caplog)
        async with room.running(app):
            if way == "plugin":
                plugin = plugins.Plugin("some")
                listen(plugin, "function")
                await app.plugins.load(plugin)
                assert await told.send() == 1
            else:
                with app.stream(events.MessageCreate):
                    assert await told.send() == 1


EMPTY_BY_ITSELF: dict[str, dict[str, Any]] = {
    "text": {"content": "hi"},
    "embed": {"embeds": [{"title": "A"}]},
    "file": {
        "attachments": [
            {"id": "1", "filename": "a", "size": 1, "url": "", "proxy_url": ""}
        ]
    },
    "buttons": {"components": [{"type": 1, "components": []}]},
    "poll": {
        "poll": {
            "question": {"text": "A or B?"},
            "answers": [],
            "allow_multiselect": False,
            "layout_type": 1,
        }
    },
    "sticker": {"sticker_items": [{"id": "1", "name": "a", "format_type": 1}]},
    "forward": {"message_reference": {"type": 1, "message_id": "1"}},
    "game": {"activity": {"type": 1}},
    "join": {"type": 7},
    "direct": {"guild_id": None},
    "bot": {"author": {"id": "8", "username": "b", "bot": True}},
    "webhook": {"webhook_id": "8"},
}


@pytest.mark.parametrize("more", EMPTY_BY_ITSELF.values(), ids=EMPTY_BY_ITSELF)
async def test_a_message_that_has_no_text_anyway_is_no_sign(
    room, caplog, more
) -> None:
    caplog.set_level(logging.INFO)
    app = room.make_bot()
    listen(app, "function")
    told = Told(room, app, caplog)

    async with room.running(app):
        assert await told.send(**more) == 0
        assert await told.send() == 1


@pytest.mark.parametrize("way", ["nobody", "everything", "intent"])
async def test_without_a_reason_the_log_says_nothing(
    room, caplog, way
) -> None:
    caplog.set_level(logging.INFO)
    wanted = WITH_TEXT if way == "intent" else intents.UNPRIVILEGED
    app = room.make_bot(
        cache=cache.Cache(messages=5), prefix="!", intents=wanted
    )
    if way == "intent":
        listen(app, "function")
    if way == "everything":  # Such as a counter of all events.
        app.listen(events.Event)(count_all)
    told = Told(room, app, caplog)

    async with room.running(app):
        assert await told.send() == 0


async def count_all(event) -> None: ...
