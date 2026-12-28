"""A fake Discord, a bot and two people for tests of buttons."""

from collections.abc import AsyncIterator

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import components
from phobos import restful


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        server.commands = [{"type": 1, "name": "open", "description": "x"}]
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
def registry(rest) -> components.ComponentRegistry:
    return components.ComponentRegistry(rest)


@pytest.fixture
def ada(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord)


@pytest.fixture
def bob(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord, name="bob")


@pytest.fixture
def people(ada, bob) -> tuple[fake_discord.FakePerson, ...]:
    return ada, bob
