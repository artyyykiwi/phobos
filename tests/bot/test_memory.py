"""A bot with a cache feeds it, shares it and fills it with people."""

import asyncio
import gc
import json
import logging
import weakref

import pytest

from bot import bot_room
import fake_discord
from phobos import bot
from phobos import cache
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import listeners
from phobos import models
from phobos import plugins
from phobos import sharding
from phobos import shared

WITH_PEOPLE = intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS
Opcode = fake_discord.Opcode


def crowd(count: int, first: int = 100) -> list[dict[str, object]]:
    """Returns the members of a server."""
    return [
        {"user": {"id": str(number), "username": f"p{number}"}, "roles": []}
        for number in range(first, first + count)
    ]


async def come(room, *numbers: int, **more: object) -> None:
    """Sends some servers, of which the bot sees only itself."""
    for number in numbers:
        server = {"id": str(number), "name": "Hall", "member_count": 9999}
        await room.discord.send(
            "GUILD_CREATE", server | {"members": crowd(1, 1)} | more
        )


def asked(room) -> list[int]:
    """Returns the servers that the bot has asked for, in order."""
    return [
        int(payload["guild_id"])
        for connection in room.discord.connections
        for payload in connection.payloads(Opcode.REQUEST_GUILD_MEMBERS)
    ]


async def settle(room, app: bot.Bot) -> None:
    """Waits until the bot has heard all that Discord has sent."""
    waiting = asyncio.create_task(app.wait_for(events.TypingStart, seconds=5))
    await asyncio.sleep(0)
    await room.discord.send(
        "TYPING_START", {"user_id": "1", "channel_id": "5", "timestamp": 1}
    )
    await waiting


# The cache of a bot


async def test_every_handler_finds_the_change_in_the_cache(room) -> None:
    memory = cache.Cache()
    app = room.make_bot(cache=memory)
    seen: list[str | None] = []

    @app.listen
    async def greet(event: events.GuildCreate) -> None:
        seen.append(app.cache.guilds[event.id].name)

    @app.listen
    async def rename(
        event: events.ChannelUpdate,
        kept: shared.Shared[cache.Cache],
    ) -> None:
        old = kept.before(event)
        seen.extend([old and old.name, kept.channels[event.id].name])

    async with room.running(app):
        channel = {"id": "20", "type": 0, "name": "old"}
        await come(room, 1, channels=[channel])
        await room.discord.send(
            "CHANNEL_UPDATE", channel | {"guild_id": "1", "name": "new"}
        )
        await fake_discord.until(lambda: len(seen) == 3)

    assert app.cache is memory
    assert seen == ["Hall", "old", "new"]


async def test_a_plugin_that_loads_later_sees_what_was_there(room) -> None:
    app = room.make_bot(cache=cache.Cache(messages=100))
    late = plugins.Plugin("late")
    seen: list[str] = []

    @late.listen
    async def note(
        event: events.MessageDelete, memory: shared.Shared[cache.Cache]
    ) -> None:
        await asyncio.sleep(0)
        old = memory.before(event)
        seen.append(old.content if old else "nothing")

    said = {"id": "7", "channel_id": "5", "author": {"id": "2"}}
    async with room.running(app):
        await room.discord.send("MESSAGE_CREATE", said | {"content": "secret"})
        await settle(room, app)
        await app.plugins.load(late)
        await room.discord.send("MESSAGE_DELETE", said)
        await fake_discord.until(lambda: seen)

    assert seen == ["secret"]


class Counting(cache.Cache):
    """Also counts the servers that come."""

    heard = 0

    @listeners.listen
    async def count(self, event: events.GuildCreate) -> None:
        self.heard += 1


async def test_a_cache_of_your_own_is_found_by_both_names(room) -> None:
    app = room.make_bot(cache=Counting())
    found: list[object] = []

    @app.listen
    async def greet(
        event: events.GuildCreate,
        plain: shared.Shared[cache.Cache],
        own: shared.Shared[Counting],
    ) -> None:
        found.extend([plain, own])

    async with room.running(app):
        await come(room, 1)
        await fake_discord.until(lambda: found)

    assert found == [app.cache, app.cache]


async def test_the_line_of_an_older_bot_feeds_it_no_second_time(room) -> None:
    memory = Counting()
    app = room.make_bot(cache=memory)
    app.add_listener(memory)
    remove = app.add_listener(memory)
    other = Counting()
    app.add_listener(other)
    app.add_listener(other)
    remove()  # The bot goes on with it.

    async with room.running(app):
        await come(room, 1)
        await settle(room, app)

    assert memory.heard == 1
    assert set(memory.guilds) == {1}
    assert other.heard == 2


async def test_who_asks_for_a_missing_cache_reads_what_to_write(
    room, caplog
) -> None:
    app = room.make_bot()
    lines = "the bot has no cache. Write bot.Bot(cache=cache.Cache(...))."

    @app.listen
    async def count(
        event: events.TypingStart, memory: shared.Shared[cache.Cache]
    ) -> None: ...

    with pytest.raises(errors.StartError) as caught:
        await app.check()
    assert caught.value.problems == (f"count wants 'memory', but {lines}",)
    with pytest.raises(errors.NotSharedError, match=r"^The bot has no"):
        async with app.dispatcher.shared.open({"memory": cache.Cache}):
            pass
    # A cache of your own is as good.
    app.share(cache.Cache, cache.Cache())
    await app.check()


def test_a_bot_without_a_cache_says_what_to_write(room) -> None:
    app = room.make_bot()

    with pytest.raises(errors.NotCachedError, match=r"Bot\(cache=cache\.Ca"):
        _ = app.cache


@pytest.mark.parametrize("name", ["cache", "_cache", "memory"])
async def test_a_bot_from_before_may_have_its_own_attribute(
    room, name
) -> None:
    class Older(bot.Bot):
        def __init__(self) -> None:
            super().__init__(
                bot_room.TOKEN,
                gateway_client=gateway.GatewayClient(
                    bot_room.TOKEN,
                    intents=intents.UNPRIVILEGED,
                    url=room.discord.url,
                ),
            )
            setattr(self, name, cache.Cache())
            self.add_listener(getattr(self, name))

    app = Older()
    async with room.running(app):
        await come(room, 1)
        await fake_discord.until(lambda: getattr(app, name).guilds)


@pytest.mark.parametrize("wrong", [True, cache.Cache, {}, "messages"])
def test_only_a_cache_is_a_cache(wrong) -> None:
    with pytest.raises(ValueError, match=r"such as bot\.Bot\(cache=cache\.C"):
        bot.Bot("fake-token", cache=wrong)


@pytest.mark.parametrize(
    ("choice", "needed"),
    [
        ({}, "GUILDS"),
        ({"members": True}, "GUILD_MEMBERS"),
        ({"messages": 5}, "GUILD_MESSAGES"),
        ({"voice_states": True}, "GUILD_VOICE_STATES"),
    ],
)
async def test_each_table_names_the_intent_that_it_needs(
    room, choice, needed
) -> None:
    every = intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS
    app = room.make_bot(cache=cache.Cache(**choice), intents=every)
    await app.check()

    without = every & ~intents.Intents[needed]
    if needed == "GUILD_MESSAGES":
        without &= ~intents.Intents.DIRECT_MESSAGES
    app = room.make_bot(cache=cache.Cache(**choice), intents=without)
    with pytest.raises(
        errors.StartError, match=rf"intents\.Intents\.{needed}"
    ):
        await app.check()
    # A table that is off needs nothing.
    if choice:
        await room.make_bot(cache=cache.Cache(), intents=without).check()


class Text(str):
    """A text that tells when nobody has it any more."""


def is_gone(thing: weakref.ref[Text]) -> bool:
    gc.collect()
    return thing() is None


@pytest.mark.parametrize("shards", [None, 1])
async def test_a_deleted_message_is_gone_while_the_bot_waits(
    room, shards
) -> None:
    more = {}
    if shards:
        more["gateway_client"] = sharding.ShardedGateway(
            "fake-token",
            intents=intents.UNPRIVILEGED,
            count=shards,
            url=room.discord.url,
        )
    app = room.make_bot(cache=cache.Cache(messages=10), **more)
    text = Text("secret")
    app.cache.feed(
        events.MessageCreate(
            id=models.Snowflake(7),
            channel_id=models.Snowflake(5),
            author=models.User(id=models.Snowflake(2)),
            content=text,
        )
    )
    alive = weakref.ref(text)
    del text
    seen: list[bool] = []

    @app.listen
    async def note(event: events.MessageDelete) -> None:
        old = app.cache.before(event)
        seen.append(old is not None and old.content == "secret")

    async with room.running(app):
        await room.discord.send(
            "MESSAGE_DELETE", {"id": "7", "channel_id": "5"}
        )
        await fake_discord.until(lambda: seen)
        # No other event comes, and still nobody holds it.
        await fake_discord.until(lambda: is_gone(alive))

    assert seen == [True]


# The people of each server


async def test_a_bot_that_keeps_members_asks_for_all_of_them(room) -> None:
    room.discord.people = {1: crowd(2500), 2: crowd(3)}
    app = room.make_bot(cache=cache.Cache(members=True), intents=WITH_PEOPLE)

    async with room.running(app):
        await come(room, 1, 2)
        await fake_discord.until(
            lambda: len(app.cache.members.get(2, ())) == 4
        )

    assert len(app.cache.members[1]) == 2501
    assert asked(room) == [1, 2]


async def test_it_asks_only_where_somebody_is_missing(room) -> None:
    everywhere = {number: crowd(2) for number in range(1, 9)}
    room.discord.people = everywhere
    app = room.make_bot(cache=cache.Cache(members=True), intents=WITH_PEOPLE)

    async with room.running(app):
        await come(room, 1, unavailable=True)
        await come(room, 2, members=crowd(3), member_count=3)
        await come(room, 3, members=crowd(3), member_count=4)
        await come(room, 4, member_count=None)
        await fake_discord.until(lambda: len(asked(room)) >= 2)
        await settle(room, app)

    assert asked(room) == [3, 4]


@pytest.mark.parametrize("memory", [None, cache.Cache(messages=5)])
async def test_without_members_it_asks_for_nobody(room, memory) -> None:
    room.discord.people = {1: crowd(2)}
    app = room.make_bot(cache=memory, intents=WITH_PEOPLE)
    if memory is None:
        # Whoever adds it by hand asks by hand, as before.
        app.add_listener(cache.Cache(members=True))

    async with room.running(app):
        await come(room, 1)
        await settle(room, app)
        await settle(room, app)

    assert asked(room) == []


async def test_a_voice_call_and_your_own_question_do_not_wait(room) -> None:
    servers = range(1, 301)
    room.discord.people = {number: crowd(1) for number in servers}
    app = room.make_bot(cache=cache.Cache(members=True), intents=WITH_PEOPLE)

    async with room.running(app):
        await come(room, *servers)
        # The greeting was a message too. More are not possible in this
        # minute, because some room stays free for what is urgent.
        await fake_discord.until(lambda: len(asked(room)) == 89)
        await fake_discord.until(lambda: app.gateway._outbox._questions)
        await app.gateway.request_guild_members(7, query="ada")
        await app.gateway.update_voice_state(1, 2)
        await fake_discord.until(
            lambda: room.discord.connection.payloads(Opcode.UPDATE_VOICE_STATE)
        )
        waiting = list(app.gateway._outbox._questions)

    # One of the cache, and yours is the next one.
    assert len(waiting) == 2
    assert json.loads(waiting[1])["d"]["query"] == "ada"


async def test_a_new_session_asks_once_for_each_server(room) -> None:
    room.discord.people_pause = 0.0
    room.discord.people = {1: crowd(2)}  # The others give no answer yet.
    app = room.make_bot(cache=cache.Cache(members=True), intents=WITH_PEOPLE)

    async with room.running(app):
        await come(room, 1, 2, 3, 4)
        await fake_discord.until(lambda: asked(room) == [1, 2])
        await settle(room, app)
        room.discord.people = {number: crowd(2) for number in range(1, 5)}
        await room.discord.connection.close(4009)
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        # Meanwhile, somebody has removed the bot from the fourth one.
        # And the answer about the second one will never come.
        await come(room, 3, 2, 1)
        await fake_discord.until(lambda: len(asked(room)) == 5)
        await settle(room, app)

    assert sorted(asked(room)[2:]) == [1, 2, 3]
    assert [len(app.cache.members[number]) for number in (1, 2, 3)] == [3] * 3


async def test_the_bot_ends_while_it_waits_for_people(room, caplog) -> None:
    app = room.make_bot(cache=cache.Cache(members=True), intents=WITH_PEOPLE)
    app.add_listener(Counting())  # Or the log says that it does nothing.
    clock = asyncio.get_running_loop()

    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            await come(room, 1, 2)
            await fake_discord.until(lambda: asked(room) == [1])
            before = clock.time()
        assert clock.time() - before < 3

    assert not caplog.records


async def test_every_shard_brings_its_own_people(room) -> None:
    first, second = 4 << 22, 5 << 22
    room.discord.people = {first: crowd(2), second: crowd(3)}
    many = sharding.ShardedGateway(
        "fake-token",
        intents=WITH_PEOPLE,
        count=2,
        max_concurrency=2,
        url=room.discord.url,
    )
    app = room.make_bot(cache=cache.Cache(members=True), gateway_client=many)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        for number, guild_id in enumerate((first, second)):
            await room.discord.find_session(number).send(
                "GUILD_CREATE", {"id": str(guild_id), "name": "Hall"}
            )
        await fake_discord.until(
            lambda: (
                [
                    len(app.cache.members.get(each, ()))
                    for each in (first, second)
                ]
                == [2, 3]
            )
        )

    assert sorted(asked(room)) == [first, second]


async def test_a_shard_without_a_connection_holds_up_no_other(room) -> None:
    silent = [2 << 22, 4 << 22, 6 << 22]  # They belong to shard 0.
    here = 5 << 22
    room.discord.people = {here: crowd(3)}
    many = sharding.ShardedGateway(
        "fake-token",
        intents=WITH_PEOPLE,
        count=2,
        max_concurrency=2,
        url=room.discord.url,
    )
    app = room.make_bot(cache=cache.Cache(members=True), gateway_client=many)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        lost, other = (room.discord.find_session(each) for each in (0, 1))
        for guild_id in silent:
            await lost.send("GUILD_CREATE", {"id": str(guild_id)})
        await fake_discord.until(lambda: asked(room))
        room.discord.is_silent = True  # Nobody can come back now.
        lost.connection.drop()
        await fake_discord.until(lambda: not app.is_connected)
        await other.send("GUILD_CREATE", {"id": str(here)})
        await fake_discord.until(
            lambda: len(app.cache.members.get(here, ())) == 3
        )

    # And no shard has more than one question at a time.
    assert asked(room) == [silent[0], here]
