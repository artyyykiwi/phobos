"""The cache says what was there before a change."""

import asyncio
import gc
import random
import weakref

import pytest

from events import cache_stories
from events import test_cache
from phobos import cache
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models

read = cache_stories.read
feed = cache_stories.feed
message = cache_stories.message


def edit(content: str, number: int = 500) -> events.MessageUpdate:
    event = read("MESSAGE_UPDATE", message(number, content=content))
    assert isinstance(event, events.MessageUpdate)
    return event


def delete(number: int = 500) -> events.MessageDelete:
    event = read("MESSAGE_DELETE", {"id": str(number), "channel_id": "10"})
    assert isinstance(event, events.MessageDelete)
    return event


ADA = {"guild_id": "1", "user": cache_stories.person(100)}
ROLE = {"guild_id": "1", "role": {"id": "1", "name": "new"}}
THREAD = {"id": "17", "guild_id": "1", "type": 11, "parent_id": "10"}

CHANGES = [
    ("CHANNEL_UPDATE", {"id": "10", "guild_id": "1"}, "channels", "name"),
    ("CHANNEL_DELETE", {"id": "10", "guild_id": "1"}, "channels", "name"),
    ("GUILD_UPDATE", {"id": "1", "name": "new"}, "guilds", "name"),
    ("GUILD_DELETE", {"id": "1"}, "guilds", "name"),
    ("GUILD_DELETE", {"id": "1", "unavailable": True}, "guilds", "name"),
    ("GUILD_EMOJIS_UPDATE", {"guild_id": "1", "emojis": []}, "guilds", "name"),
    (
        "GUILD_STICKERS_UPDATE",
        {"guild_id": "1", "stickers": []},
        "guilds",
        "name",
    ),
    ("GUILD_MEMBER_UPDATE", ADA, "members", "nick"),
    ("GUILD_MEMBER_REMOVE", ADA, "members", "nick"),
    ("GUILD_ROLE_UPDATE", ROLE, "roles", "name"),
    ("GUILD_ROLE_DELETE", {"guild_id": "1", "role_id": "1"}, "roles", "name"),
    ("THREAD_UPDATE", THREAD | {"name": "new"}, "threads", "parent_id"),
    ("THREAD_DELETE", THREAD, "threads", "parent_id"),
    ("MESSAGE_UPDATE", message(500, content="new"), "messages", "content"),
    ("MESSAGE_DELETE", message(500), "messages", "content"),
    (
        "VOICE_STATE_UPDATE",
        {"guild_id": "1", "user_id": "101"},
        "voice_states",
        "channel_id",
    ),
]
"""Each event that says what changed, its table, and a field to look at."""

BEFORE = {
    "channels": "general",
    "guilds": "server 1",
    "members": "boss",
    "roles": "@everyone",
    "threads": 10,
    "messages": "hi",
    "voice_states": 11,
}
"""What stands in this field at the start."""


def known() -> cache.Cache:
    """Returns a cache that knows two servers and a message."""
    memory = cache_stories.full(1, 2)
    feed(memory, "MESSAGE_CREATE", **message(500))
    return memory


@pytest.mark.parametrize(("name", "data", "table", "field"), CHANGES)
def test_it_knows_what_was_there(name, data, table, field):
    memory = known()
    event = read(name, data)

    # Nobody has told the cache about it, so nothing has changed yet.
    assert getattr(memory.before(event), field) == BEFORE[table]
    memory.feed(event)
    assert getattr(memory.before(event), field) == BEFORE[table]
    # Neither does it matter what comes later.
    feed(memory, "GUILD_DELETE", id="1")
    assert getattr(memory.before(event), field) == BEFORE[table]


@pytest.mark.parametrize(("name", "data", "table", "field"), CHANGES)
def test_it_does_not_make_up_what_nobody_knew(name, data, table, field):
    memory = cache_stories.full(2)
    event = read(name, data)
    assert memory.before(event) is None

    memory.feed(event)
    feed(memory, "GUILD_CREATE", **cache_stories.server(1))
    assert memory.before(event) is None


@pytest.mark.parametrize(
    ("name", "data", "table", "field"),
    [each for each in CHANGES if each[2] != "guilds"],
)
def test_a_table_that_is_off_says_how_to_turn_it_on(name, data, table, field):
    off = 0 if table == "messages" else False
    memory = cache_stories.full(1, **{table: off})
    event = read(name, data)

    for _ in range(2):
        with pytest.raises(errors.NotCachedError, match=f"Cache\\({table}="):
            memory.before(event)
        memory.feed(event)


def test_many_deleted_messages_come_together():
    memory = known()
    feed(memory, "MESSAGE_CREATE", **message(501, content="two"))
    event = read("MESSAGE_DELETE_BULK", {"ids": ["501", "9", "500"]} | HERE)
    memory.feed(event)

    assert [each.content for each in memory.before(event)] == ["two", "hi"]
    nothing = read("MESSAGE_DELETE_BULK", {"ids": ["501"]} | HERE)
    memory.feed(nothing)
    assert memory.before(nothing) == ()


HERE = {"channel_id": "10", "guild_id": "1"}


def test_each_of_two_quick_changes_has_its_own_past():
    memory = known()
    first, second, end = edit("one"), edit("two"), delete()
    for event in (first, second, end):
        memory.feed(event)

    # The events are about one message, so they are equal.
    assert first == second
    assert memory.before(first).content == "hi"
    assert memory.before(second).content == "one"
    assert memory.before(end).content == "two"


def test_a_change_that_changes_nothing_has_a_past_too():
    memory = known()
    event = edit("hi")
    memory.feed(event)

    old = memory.before(event)
    assert type(old) is events.MessageCreate
    assert old.content == "hi"


def test_a_person_without_a_name_is_nobody():
    memory = known()
    for name in ("GUILD_MEMBER_UPDATE", "GUILD_MEMBER_REMOVE"):
        assert memory.before(read(name, {"guild_id": "1"})) is None
    call = read("VOICE_STATE_UPDATE", {"user_id": "101"})
    assert memory.before(call) is None


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("MESSAGE_CREATE", message(500)),
        ("GUILD_CREATE", cache_stories.server(1)),
        ("GUILD_MEMBER_ADD", ADA),
        ("USER_UPDATE", cache_stories.person(9)),
        ("BRAND_NEW", {}),
    ],
)
def test_an_event_that_changes_nothing_is_refused(name, data):
    memory = known()
    event = read(name, data)
    kind = type(event).__name__

    with pytest.raises(ValueError, match=f"about {kind}.*MessageUpdate"):
        memory.before(event)


@pytest.mark.parametrize("wrong", [500, None, "MESSAGE_DELETE", models.Role])
def test_only_an_event_has_a_past(wrong):
    with pytest.raises(ValueError, match="the event of your handler"):
        known().before(wrong)


def test_a_cache_that_hears_nothing_does_not_say_none():
    memory = cache.Cache(messages=100)

    with pytest.raises(errors.NotCachedError, match="hears no events"):
        memory.before(delete())

    listeners.Dispatcher().add_listener(memory)
    assert memory.before(delete()) is None


def test_nobody_knows_what_was_before_the_old_one():
    # The next one after it is known, but that would be a wrong answer.
    memory = known()
    memory.feed(edit("one"))
    last = edit("two")
    memory.feed(last)

    for kept in (memory.before(last), memory.messages[500]):
        assert isinstance(kept, events.MessageUpdate)
        with pytest.raises(errors.NotCachedError, match="your handler got"):
            memory.before(kept)


class Text(str):
    """A text that tells when nobody has it any more."""


def secret(memory: cache.Cache, number: int = 500) -> weakref.ref[Text]:
    """Puts a message into the cache, and returns its text."""
    text = Text("secret")
    kept = read("MESSAGE_CREATE", message(number))
    memory.feed(models.replace(kept, content=text))
    return weakref.ref(text)


def test_a_deleted_message_is_gone_with_its_event():
    memory = cache.Cache(messages=100)
    text = secret(memory)
    event = delete()
    memory.feed(event)
    gc.collect()
    assert memory.before(event).content == "secret"

    del event
    assert text() is None


def test_an_edited_message_leaves_no_older_ones_behind():
    # The newest one stays in the cache, and must hold no other.
    memory = cache.Cache(messages=100)
    text = secret(memory)
    memory.feed(edit("one"))
    assert text() is None

    changed = models.replace(edit("two"), content=Text("two"))
    text = weakref.ref(changed.content)
    memory.feed(changed)
    del changed
    assert memory.messages[500].content == "two"
    memory.feed(edit("three"))
    assert text() is None
    assert len(memory._things_before._known) == 1


def test_a_cache_without_messages_keeps_none():
    memory = cache.Cache()
    text = secret(memory)
    changed = models.replace(edit("one"), content=Text("one"))
    later = weakref.ref(changed.content)
    memory.feed(changed)
    event = delete()
    memory.feed(event)

    del changed
    assert text() is None
    assert later() is None
    assert not memory._things_before._known


def test_an_edited_message_in_the_cache_is_a_full_copy_of_its_event():
    memory = known()
    event = edit("one")
    memory.feed(event)

    assert memory.messages[500] is not event
    assert repr(memory.messages[500]) == repr(event)


async def test_every_handler_sees_it_in_any_order() -> None:
    dispatcher = listeners.Dispatcher()
    memory = cache.Cache(messages=100)
    seen: list[tuple[str, str | None]] = []

    def note(name: str, event: events.MessageDelete) -> None:
        old = memory.before(event)
        seen.append((name, old.content if old else None))

    async def look(name: str, event: events.MessageDelete) -> None:
        note(name, event)
        for _ in range(5):
            await asyncio.sleep(0)
        note(f"{name}, later", event)

    @dispatcher.listen
    async def above(event: events.MessageDelete) -> None:
        await look("above", event)

    dispatcher.add_listener(memory)

    @dispatcher.listen
    async def below(event: events.MessageDelete) -> None:
        await look("below", event)

    @dispatcher.listen(events.MessageEvent)
    async def group(event: events.MessageEvent) -> None:
        if isinstance(event, events.MessageDelete):
            await look("group", event)

    for content in ("one", "two"):
        dispatcher.dispatch(read("MESSAGE_CREATE", message(500)))
        dispatcher.dispatch(edit(content))
        dispatcher.dispatch(delete())
    await dispatcher.finish()

    assert not memory.messages
    names = ("above", "below", "group")
    assert sorted(seen) == sorted(
        (f"{name}{when}", content)
        for name in names
        for when in ("", ", later")
        for content in ("one", "two")
    )


async def test_nothing_is_left_when_the_last_handler_has_ended() -> None:
    dispatcher = listeners.Dispatcher()
    memory = cache.Cache(messages=100)
    dispatcher.add_listener(memory)
    may_end = asyncio.Event()

    @dispatcher.listen
    async def slow(event: events.MessageDelete) -> None:
        await may_end.wait()
        assert memory.before(event).content == "secret"

    text = secret(memory)
    dispatcher.dispatch(delete())
    for _ in range(5):
        await asyncio.sleep(0)
    assert text() is not None

    may_end.set()
    await dispatcher.finish()
    await asyncio.sleep(0)
    assert text() is None


async def test_a_waiting_event_keeps_its_past() -> None:
    dispatcher = listeners.Dispatcher()
    memory = cache.Cache(messages=100)
    dispatcher.add_listener(memory)
    secret(memory, 500)
    secret(memory, 501)

    with dispatcher.stream(events.MessageDelete) as deleted:
        dispatcher.dispatch(delete(500))
        dispatcher.dispatch(delete(501))
        await dispatcher.finish()
        assert not memory.messages
        for number in (500, 501):
            assert memory.before(await anext(deleted)).id == number


async def test_a_cache_that_hears_everything_twice_is_still_right() -> None:
    once, twice = cache_stories.full(), cache_stories.full()
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(twice)
    dispatcher.add_listener(twice)
    chance = random.Random(3)
    compared = 0
    for _ in range(3_000):
        event = test_cache.random_event(chance)
        once.feed(event)
        dispatcher.dispatch(event)
        await dispatcher.finish()
        assert cache_stories.everything(once) == cache_stories.everything(
            twice
        )
        try:
            old = once.before(event)
        except ValueError:
            continue
        compared += old is not None
        assert repr(twice.before(event)) == repr(old), event
    assert compared > 500
