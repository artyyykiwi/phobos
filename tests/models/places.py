"""Roles and members as Discord sends them, and where they act."""

import pytest

from phobos import errors
from phobos import models

HERE = 100
"""The server that an event or a call is about."""

THERE = 200
"""Another server."""

ROLE = {"id": "5", "name": "Mods", "permissions": "0", "position": 1}
USER = {"id": "7", "username": "ada"}
MEMBER = {"user": USER, "roles": ["5"], "joined_at": None}
PARTIAL = {"roles": ["5"], "joined_at": None}
"""A member next to a person. Discord leaves `user` out then."""

STICKER = {"id": "8", "name": "wave", "format_type": 1}


async def acts_in(guild_id: int, thing, client) -> None:
    """Checks where a role or a member really acts."""
    assert thing.guild_id == guild_id
    if isinstance(thing, models.Role):
        await thing.delete()
        assert client.last == ("delete_guild_role", guild_id, thing.id)
        return
    await thing.add_role(5)
    assert client.last == ("add_guild_member_role", guild_id, 7, 5)


async def does_not_act(thing, client) -> None:
    """Checks that it says so when nobody knows the server."""
    assert thing.guild_id is None
    text = "does not know its server.*guild_id="
    with pytest.raises(errors.NotConnectedError, match=text):
        if isinstance(thing, models.Role):
            await thing.delete()
        else:
            await thing.add_role(5)
    assert client.calls == []


def message(**more: object) -> dict[str, object]:
    return {"id": "9", "channel_id": "10", "author": USER} | more
