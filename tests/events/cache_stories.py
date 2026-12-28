"""Events the way Discord sends them, and caches that heard them."""

from collections.abc import Mapping

import msgspec

from phobos import cache
from phobos import events


def read(name: str, value: object) -> events.Event:
    return events.decode(name, msgspec.json.encode(value))


def feed(memory: cache.Cache, name: str, /, **value: object) -> None:
    """Feeds one event, written the way Discord sends it."""
    memory.feed(read(name, value))


def person(number: int, name: str = "ada") -> dict:
    return {"id": str(number), "username": name}


def server(number: int = 1, **more: object) -> dict:
    """What Discord sends for a server. Its channels name no server."""
    return {
        "id": str(number),
        "name": f"server {number}",
        "owner_id": "100",
        "member_count": 2,
        "roles": [{"id": str(number), "name": "@everyone"}],
        "channels": [
            {"id": f"{number}0", "type": 0, "name": "general"},
            {"id": f"{number}1", "type": 2, "name": "Talk"},
        ],
        "threads": [
            {"id": f"{number}7", "type": 11, "parent_id": f"{number}0"}
        ],
        "members": [
            {"user": person(100), "roles": [], "nick": "boss"},
            {"user": person(101, "bob"), "roles": []},
        ],
        "voice_states": [
            {"user_id": "101", "channel_id": f"{number}1", "session_id": "v"}
        ],
    } | more


EVERYTHING = {"members": True, "messages": 100, "voice_states": True}


def full(*numbers: int, **options) -> cache.Cache:
    """Returns a cache that keeps everything and knows some servers."""
    memory = cache.Cache(**(EVERYTHING | options))
    for number in numbers:
        feed(memory, "GUILD_CREATE", **server(number))
    return memory


def message(number: int, **more: object) -> dict:
    return {
        "id": str(number),
        "channel_id": "10",
        "guild_id": "1",
        "author": person(100),
        "content": "hi",
    } | more


def written(table: Mapping[int, object]) -> dict[int, str]:
    """Writes every field down, because `==` looks only at the ID."""
    return {key: repr(value) for key, value in table.items()}


def everything(memory: cache.Cache) -> dict[str, dict]:
    """Copies all that a cache knows, to compare it later."""
    return {
        "guilds": written(memory.guilds),
        "channels": written(memory.channels),
        "roles": written(memory.roles),
        "threads": written(memory.threads),
        "members": {
            key: written(each) for key, each in memory.members.items()
        },
        "messages": written(memory.messages),
        "voice_states": {
            key: written(each) for key, each in memory.voice_states.items()
        },
    }
