"""A bot without `Bot`, and files with plugins, for several test files."""

import asyncio
import contextlib
import importlib
import json
import os
import pathlib
import sys
import textwrap
from typing import Any

import fake_discord
from phobos import commands
from phobos import components
from phobos import events
from phobos import listeners
from phobos import plugins
from phobos import restful

SERVER, OTHER_SERVER = 20, 21


class Room:
    """Every registry, a manager for plugins, and Ada who uses them."""

    def __init__(
        self,
        discord: fake_discord.FakeREST,
        rest: restful.RESTClient,
        *,
        patience: float = 5,
    ) -> None:
        self.discord = discord
        self.rest = rest
        self.dispatcher = listeners.Dispatcher()
        self.commands = commands.CommandRegistry(rest)
        self.components = components.ComponentRegistry(rest)
        for registry in (self.commands, self.components):
            self.dispatcher.subscribe(
                events.InteractionCreate, registry.handle
            )
        self._own_handlers = self.dispatcher.handlers
        self.plugins = plugins.PluginManager(
            self,
            dispatcher=self.dispatcher,
            commands=self.commands,
            components=self.components,
            patience=patience,
        )
        self.ada = fake_discord.FakePerson(discord)
        self.notes: list[Any] = []
        """Where a plugin from a file can write what happens."""

    def person(self, server: int | None) -> fake_discord.FakePerson:
        """Returns someone in another server, or in a direct message."""
        return fake_discord.FakePerson(self.discord, guild_id=server)

    def send(self, name: str, raw: dict[str, Any]) -> None:
        """Gives the bot an event, and does not wait."""
        event = events.decode(name, json.dumps(raw).encode())
        self.dispatcher.dispatch(event)

    async def say(self, text: str, *, server: int | None = SERVER) -> None:
        """Writes a message, and waits until every handler is done."""
        self.send("MESSAGE_CREATE", self.person(server).write(text))
        await self.dispatcher.finish()

    async def do(self, raw: dict[str, Any]) -> None:
        """Sends what somebody did, and waits until it is done."""
        self.send("INTERACTION_CREATE", raw)
        await self.dispatcher.finish()

    async def upload(self) -> None:
        """Tells Discord which commands there are."""
        await self.rest.set_commands(9, self.commands.payload())

    async def use(
        self, path: str, *, server: int | None = SERVER, **values: object
    ) -> dict[str, Any]:
        """Runs a slash command, and returns the message it answers."""
        await self.upload()
        person = self.person(server)
        await self.do(person.use(path, **values))
        return self.discord.answers[person.tokens[-1]]["message"]

    async def press(
        self, label: str, message: dict[str, Any], *, server=SERVER
    ) -> dict[str, Any] | None:
        """Clicks a button, and returns the message after that."""
        person = self.person(server)
        await self.do(person.press(label, message))
        answer = self.discord.answers.get(person.tokens[-1], {})
        return answer.get("message")

    def later(self) -> list[str]:
        """Returns the texts of all answers after the first one."""
        return [message["content"] for message in self.discord.channels[0]]

    def leftovers(self) -> list[object]:
        """Returns what plugins have added and not removed."""
        return [
            *(
                handler.name
                for handler in self.dispatcher.handlers
                if handler not in self._own_handlers
            ),
            *(command.name for command in self.commands.payload()),
        ]


class Folder:
    """The package `my_bot`, which only this test has."""

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root / "my_bot"
        for package in (self.root, self.root / "plugins"):
            package.mkdir()
            (package / "__init__.py").touch()

    def write(self, name: str, text: str) -> pathlib.Path:
        """Writes a file, such as `plugins.dice` or `plugins.music.x`.

        Every file gets the same time. That is how a quick edit looks,
        because Python compares only whole seconds.
        """
        path = self.root.joinpath(*name.split(".")).with_suffix(".py")
        path.parent.mkdir(exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
        os.utime(path, (1_700_000_000, 1_700_000_000))
        return path

    @staticmethod
    def modules() -> dict[str, object]:
        """Returns what Python has loaded of this package."""
        return {
            name: module
            for name, module in sys.modules.items()
            if name.partition(".")[0] == "my_bot"
        }


@contextlib.contextmanager
def opened_folder(root: pathlib.Path, monkeypatch):
    """Lets Python find the package, and forgets it at the end."""
    monkeypatch.syspath_prepend(root)
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    folder = Folder(root)
    importlib.invalidate_caches()
    yield folder
    for name in folder.modules():
        del sys.modules[name]


def own_tasks() -> set[asyncio.Task[Any]]:
    """Returns every task that does not belong to the fake Discord.

    On Windows, the event loop has a task for each open port, and makes
    a new one after each connection.
    """
    strange = ("aiohttp", "accept_coro")
    return {
        task
        for task in asyncio.all_tasks()
        if not any(name in repr(task) for name in strange)
    }


async def settle() -> None:
    """Lets every task go on that has nothing to wait for."""
    for _ in range(10):
        await asyncio.sleep(0)
