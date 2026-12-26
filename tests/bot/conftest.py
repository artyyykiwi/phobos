"""A small Discord for the tests of whole bots."""

from collections.abc import AsyncIterator

import pytest

from bot import bot_room
import fake_discord
from phobos import gateway
from phobos import restful


@pytest.fixture(autouse=True)
def never_the_real_discord(monkeypatch) -> None:
    """Leads a bot without a room nowhere, also when a test fails."""
    for client, url in (
        (gateway.GatewayClient, "ws://127.0.0.1:9"),
        (restful.RESTClient, "http://127.0.0.1:9"),
    ):
        monkeypatch.setitem(client.__init__.__kwdefaults__, "url", url)


@pytest.fixture
async def room() -> AsyncIterator[bot_room.Room]:
    """Discord's gateway and its REST API on this computer."""
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
        yield bot_room.Room(discord, api)
