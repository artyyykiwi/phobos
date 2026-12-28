"""What the cache keeps can act, whatever has changed it since."""

from collections.abc import Iterator, Mapping

import msgspec

from phobos import cache
from phobos import events
from phobos import models
from phobos import restful

BOT = {"id": "9", "username": "bot"}
ADA = {"user": {"id": "7", "username": "ada"}, "roles": ["50", "51"]}
THREAD = {"id": "12", "type": 11, "parent_id": "10", "guild_id": "20"}
JOINED = {"id": "12", "user_id": "9", "flags": 0}
SAID = {"id": "30", "channel_id": "10", "author": ADA["user"]}

HOME = {
    "id": "20",
    "name": "Home",
    "roles": [{"id": "50", "name": "a"}, {"id": "51", "name": "b"}],
    "channels": [{"id": "10", "type": 0, "name": "general"}],
    "threads": [{"id": "11", "type": 11, "parent_id": "10"}],
    "members": [ADA],
    "voice_states": [{"user_id": "7", "channel_id": "13", "member": ADA}],
}

NEWS: tuple[tuple[str, dict[str, object]], ...] = (
    (
        "READY",
        {"user": BOT, "session_id": "x", "resume_gateway_url": "wss://x"},
    ),
    ("GUILD_CREATE", HOME),
    ("GUILD_UPDATE", {"id": "20", "name": "Our home"}),
    ("GUILD_EMOJIS_UPDATE", {"guild_id": "20", "emojis": [{"id": "60"}]}),
    (
        "GUILD_STICKERS_UPDATE",
        {"guild_id": "20", "stickers": [{"id": "61", "name": "wave"}]},
    ),
    (
        "GUILD_ROLE_UPDATE",
        {"guild_id": "20", "role": {"id": "50", "name": "c"}},
    ),
    ("CHANNEL_CREATE", {"id": "13", "type": 2, "guild_id": "20"}),
    ("CHANNEL_UPDATE", {"id": "10", "type": 0, "guild_id": "20"}),
    ("THREAD_CREATE", THREAD),
    ("THREAD_MEMBER_UPDATE", JOINED | {"guild_id": "20"}),
    (
        "THREAD_MEMBERS_UPDATE",
        {"id": "12", "guild_id": "20", "member_count": 1}
        | {"added_members": [JOINED | {"member": {"user": BOT}}]},
    ),
    ("THREAD_UPDATE", THREAD | {"name": "news"}),
    (
        "THREAD_LIST_SYNC",
        {"guild_id": "20", "threads": [THREAD], "members": [JOINED]},
    ),
    (
        "GUILD_MEMBERS_CHUNK",
        {"guild_id": "20", "members": [{"user": BOT, "roles": ["51"]}]}
        | {"chunk_index": 0, "chunk_count": 1},
    ),
    ("GUILD_MEMBER_UPDATE", ADA | {"guild_id": "20", "nick": "a"}),
    ("USER_UPDATE", BOT | {"username": "robot"}),
    ("GUILD_ROLE_DELETE", {"guild_id": "20", "role_id": "51"}),
    ("MESSAGE_CREATE", SAID | {"guild_id": "20", "content": "hi"}),
    ("MESSAGE_UPDATE", SAID | {"guild_id": "20", "content": "hello"}),
    (
        "VOICE_STATE_UPDATE",
        {"guild_id": "20", "user_id": "9", "channel_id": "13"}
        | {"member": {"user": BOT, "roles": []}},
    ),
    ("GUILD_DELETE", {"id": "20", "unavailable": True}),
)
"""Every event that puts something into the cache or changes it."""


def list_connected(thing: object, where: str) -> Iterator[tuple[str, object]]:
    """Yields every object with methods, and the way to it."""
    if isinstance(thing, models.Connected):
        yield where, thing
    if isinstance(thing, msgspec.Struct):
        for name in thing.__struct_fields__:
            yield from list_connected(getattr(thing, name), f"{where}.{name}")
    if isinstance(thing, Mapping):
        for key, value in thing.items():
            yield from list_connected(value, f"{where}[{key}]")
    if isinstance(thing, tuple):
        for index, value in enumerate(thing):
            yield from list_connected(value, f"{where}[{index}]")


async def test_everything_in_the_cache_can_act_after_each_event() -> None:
    memory = cache.Cache(members=True, messages=10, voice_states=True)
    seen = set[type]()

    async with restful.RESTClient("fake-token") as rest:
        for name, data in NEWS:
            raw = msgspec.json.encode(data)
            memory.feed(events.decode(name, raw, client=rest))
            for view in (
                "guilds",
                "channels",
                "threads",
                "roles",
                "members",
                "messages",
                "voice_states",
            ):
                for where, thing in list_connected(
                    getattr(memory, view), f"after {name}: {view}"
                ):
                    seen.add(type(thing))
                    assert getattr(thing, "_client", None) is rest, where
                    if isinstance(thing, models.Role | models.Member):
                        assert thing.guild_id == 20, where

    # The events went into the cache and did something there.
    assert memory.guilds[20].unavailable
    assert memory.members[20][7].roles == (50,)
    assert memory.members[20][9].user.username == "robot"
    assert memory.threads[12].member is not None
    assert memory.voice_states[20][7].member.user.username == "ada"
    assert memory.voice_states[20][9].member.user.username == "bot"
    assert models.Sticker in seen
