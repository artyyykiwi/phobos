"""A small Discord with whole bots in it, for several test files."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import dataclasses
import datetime
from typing import Any

import fake_discord
from phobos import bot
from phobos import gateway
from phobos import intents as intents_lib
from phobos import plugins
from phobos import restful

TOKEN = "fake-token"
SOON = datetime.timedelta(milliseconds=5)


@dataclasses.dataclass
class Room:
    """Discord's gateway and its REST API, and bots that use both."""

    discord: fake_discord.FakeGateway
    api: fake_discord.FakeREST

    def make_bot(
        self,
        *,
        token: str = TOKEN,
        intents: intents_lib.Intents = intents_lib.UNPRIVILEGED,
        **settings: Any,
    ) -> bot.Bot:
        """Returns a bot that knows the way to this Discord."""
        known: dict[str, Any] = {
            "gateway_client": gateway.GatewayClient(
                token, intents=intents, url=self.discord.url
            ),
            "rest_client": restful.RESTClient(token, url=self.api.url),
        }
        return bot.Bot(token, **known | settings)

    @contextlib.asynccontextmanager
    async def running(
        self, app: bot.Bot, prepare: bot.PrepareFunction | None = None
    ) -> AsyncIterator[asyncio.Task[None]]:
        """Runs a bot, and ends it as Ctrl+C would."""
        count = len(self.discord.sessions)
        task = asyncio.create_task(app.start(prepare))
        try:
            await fake_discord.until(
                lambda: len(self.discord.sessions) > count or task.done()
            )
            if task.done():
                task.result()
            yield task
        finally:
            task.cancel()
            await asyncio.wait([task])

    async def do(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Sends what somebody did, and returns the first answer."""
        await self.discord.send("INTERACTION_CREATE", raw)
        token = raw["token"]
        await fake_discord.until(lambda: token in self.api.answers)
        return self.api.answers[token]

    def said(self) -> list[str]:
        """Returns the texts in Ada's channel, oldest first."""
        return [message["content"] for message in self.api.channels[5]]

    def answers_to_clicks(self) -> list[str]:
        """Returns the texts of all answers after the first one.

        The first answer to a click only says that the bot heard it.
        """
        return [message["content"] for message in self.api.channels[0]]

    def uploads(self) -> list[list[str]]:
        """Returns the names in every upload of commands."""
        return [
            [command["name"] for command in call.json]
            for call in self.api.calls
            if (call.method, call.path) == ("PUT", "/applications/9/commands")
        ]


class Noted(plugins.Plugin):
    """Notes when it loads and when it unloads."""

    def __init__(self, name: str, notes: list[str], *, slow: float = 0):
        super().__init__(name)
        self._notes = notes
        self._slow = slow

    async def on_load(self, scope: plugins.Scope) -> None:
        self._notes.append(f"{self.name} loads")
        await scope.enter(self._note_the_end())

    @contextlib.asynccontextmanager
    async def _note_the_end(self) -> AsyncIterator[None]:
        yield
        self._notes.append(f"{self.name} unloads")
        await asyncio.sleep(self._slow)
