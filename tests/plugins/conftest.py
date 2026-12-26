"""A room and a folder for the tests of plugins."""

from collections.abc import AsyncIterator, Iterator

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import restful
from plugins import plugin_room


@pytest.fixture
async def room() -> AsyncIterator[plugin_room.Room]:
    """A bot with every registry, and a manager for its plugins."""
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        room = plugin_room.Room(discord, rest)
        yield room
        await room.plugins.unload_all()


@pytest.fixture
def folder(tmp_path, monkeypatch) -> Iterator[plugin_room.Folder]:
    """An empty package for plugins, which Python can import."""
    with plugin_room.opened_folder(tmp_path, monkeypatch) as folder:
        yield folder
