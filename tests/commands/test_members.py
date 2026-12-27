"""A command can ask for a whole member, and not only for an ID."""

from collections.abc import AsyncIterator, Sequence
import logging
from typing import override

import msgspec
import pytest

import fake_discord
from phobos import commands
from phobos import events
from phobos import interactions
from phobos import restful


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as fake:
        yield fake


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    async with restful.RESTClient("fake-token", url=discord.url) as client:
        yield client


class Greet(commands.Command):
    """The class style."""

    name = "greet"
    description = "Greet someone"
    who = commands.member("Whom")
    other = commands.member("And whom", default=None)
    text = commands.string("What to say", default="", autocomplete=True)

    @override
    async def suggest(self, option: str, text: str) -> Sequence[str]:
        try:
            return [self.who.display_name]
        except AttributeError:
            return ["nobody"]

    @override
    async def run(self, context: interactions.Context) -> None:
        names = [one.display_name for one in (self.who, self.other) if one]
        await context.respond(" and ".join(names))


@pytest.fixture
async def registry(rest) -> commands.CommandRegistry:
    registry = commands.CommandRegistry(rest)
    registry.add(Greet())
    await rest.set_commands(9, registry.payload())
    return registry


def read(raw: object) -> events.InteractionCreate:
    event = events.decode("INTERACTION_CREATE", msgspec.json.encode(raw))
    assert isinstance(event, events.InteractionCreate)
    return event


async def test_a_slash_command_gets_the_member(discord, registry) -> None:
    ada = fake_discord.FakePerson(discord)

    await registry.handle(read(ada.use("greet", who="7")))
    assert ada.answer["message"]["content"] == "person7"
    await registry.handle(read(ada.use("greet", who="7", other="8")))
    assert ada.answer["message"]["content"] == "person7 and person8"


async def test_someone_who_is_not_in_the_server_is_explained(
    discord, registry, caplog
) -> None:
    ada = fake_discord.FakePerson(discord, guild_id=None)

    await registry.handle(read(ada.use("greet", who="7")))

    assert ada.answer["message"]["content"] == (
        "`who` must be a person from this server."
    )
    # Nothing is wrong with the bot, so its owner reads nothing.
    assert caplog.records == []


async def test_suggestions_come_although_discord_sends_no_member_yet(
    discord, registry, caplog
) -> None:
    caplog.set_level(logging.WARNING)
    ada = fake_discord.FakePerson(discord)

    await registry.handle(read(ada.type("greet", "text", "x", who="7")))

    assert [each["name"] for each in ada.answer["data"]["choices"]] == [
        "nobody"
    ]
    assert caplog.records == []


async def test_discord_offers_a_list_of_people(discord, registry) -> None:
    (command,) = discord.commands

    assert command["options"][0] == {
        "type": 6,
        "name": "who",
        "description": "Whom",
        "required": True,
    }
