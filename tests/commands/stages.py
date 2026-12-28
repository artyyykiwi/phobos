"""A bot with people around it, for tests of whole commands."""

from collections.abc import AsyncIterator
import contextlib
import json
from typing import Any

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import components
from phobos import events
from phobos import permissions
from phobos import restful

SERVER, HERE = 20, 5
"""Where all of them are, except the stranger."""


class Stage:
    """A bot, and three people.

    Ada has no rights. The boss can ban people. The stranger writes
    direct messages.
    """

    def __init__(
        self, discord: fake_discord.FakeREST, rest: restful.RESTClient
    ) -> None:
        self.discord = discord
        self.rest = rest
        self.registry = commands.CommandRegistry(rest)
        self.buttons = components.ComponentRegistry(rest)
        ban = int(permissions.Permissions.BAN_MEMBERS)
        self.ada = fake_discord.FakePerson(discord)
        self.boss = fake_discord.FakePerson(discord, permissions=ban)
        self.stranger = fake_discord.FakePerson(discord, guild_id=None)
        discord.permissions[HERE, self.ada.id] = 0
        discord.permissions[HERE, self.boss.id] = ban

    async def upload(self) -> None:
        """Tells Discord which commands there are now."""
        await self.rest.set_commands(9, self.registry.payload())

    async def use(self, person, path: str, **values: object) -> str:
        """Uploads the commands, and uses one of them."""
        await self.upload()
        return await self.send(person, person.use(path, **values))

    async def suggest(
        self, person, path: str, option: str, text: str, **values: object
    ) -> list[str]:
        """Types into an option, and returns what the person sees."""
        await self.upload()
        await self.handle(person.type(path, option, text, **values))
        return [each["name"] for each in person.answer["data"]["choices"]]

    async def send(self, person, raw: dict[str, Any]) -> str:
        """Handles what a person did, and returns what they read."""
        await self.handle(raw)
        answer = person.answer
        if answer["type"] == 6:  # A click, and the text comes after it.
            return self.discord.channels[0][-1]["content"]
        return answer["message"]["content"]

    async def handle(self, raw: dict[str, Any]) -> None:
        event = self._read("INTERACTION_CREATE", raw)
        await self.registry.handle(event)
        await self.buttons.handle(event)

    async def say(self, person, text: str, **changes: object) -> list[str]:
        """Writes into the channel, and returns what the bot answers.

        Args:
            person: Who writes.
            text: The message.
            **changes: More fields of the message, such as `mentions`.
        """
        raw = person.write(text) | changes
        channel = self.discord.channels[person.channel_id]
        size = len(channel)
        reader = chat.ChatReader(self.registry, self.rest, prefix="!")
        await reader.handle(self._read("MESSAGE_CREATE", raw))
        return [message["content"] for message in channel[size:]]

    def _read(self, name: str, raw: dict[str, Any]) -> events.Event:
        """Reads an event, whose objects can act."""
        return events.decode(name, json.dumps(raw).encode(), client=self.rest)

    def questions(self) -> list[str]:
        """Returns what the bot has asked Discord about."""
        calls = self.discord.calls
        return [call.path for call in calls if call.method == "GET"]


@contextlib.asynccontextmanager
async def open_stage() -> AsyncIterator[Stage]:
    """Starts Discord, and a bot that uses it."""
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        yield Stage(discord, rest)
