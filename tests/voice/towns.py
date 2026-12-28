"""One server with voice channels, a bot without `bot.Bot`, and people."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import dataclasses
import threading
from typing import Any

import fake_discord
from phobos import gateway
from phobos import intents as intents_lib
from phobos import listeners
from phobos import models
from phobos import voice

GUILD, LOUNGE, STUDIO = 20, 2, 3
BOT, ADA = 1, 11


@dataclasses.dataclass
class Town:
    """Everything that `voice.join` needs, with real sockets between."""

    discord: fake_discord.FakeGateway
    channels: fake_discord.FakeChannels
    client: gateway.GatewayClient
    dispatcher: listeners.Dispatcher
    lag: float = 0
    """How many seconds later the bot hears each event. The gateway and
    the voice server have lines of their own."""

    @property
    def lounge(self) -> fake_discord.FakeVoice:
        """The voice server of the first channel."""
        return self.channels.rooms[LOUNGE]

    def join(
        self, channel_id: int = LOUNGE, **changes: Any
    ) -> contextlib.AbstractAsyncContextManager[voice.VoiceClient]:
        """Joins as the bot."""
        values: dict[str, Any] = {
            "user_id": BOT,
            "guild_id": GUILD,
            "channel_id": channel_id,
        }
        return voice.join(self.client, self.dispatcher, **values | changes)

    def ada(self, channel_id: int = LOUNGE) -> voice.VoiceClient:
        """Returns a person who can go into a channel."""
        return visit(self.channels.rooms[channel_id])

    def heard(self, channel_id: int = LOUNGE) -> int:
        """Returns how many sounds of the bot have arrived, no silence."""
        return len(
            [
                sound
                for sound in self.channels.rooms[channel_id].heard_from(BOT)
                if sound.payload != fake_discord.SILENCE
            ]
        )

    def speaking(self) -> list[int]:
        """Returns what the bot said about its microphone, in order."""
        caller = self.lounge.find(BOT)
        said = caller.payloads(fake_discord.VoiceOpcode.SPEAKING)
        return [each["speaking"] for each in said]


@contextlib.asynccontextmanager
async def open_town(
    *, intents: intents_lib.Intents = intents_lib.UNPRIVILEGED
) -> AsyncGenerator[Town]:
    """Starts Discord, and a bot that only hands events on."""
    async with (
        asyncio.timeout(30),
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeChannels(GUILD, LOUNGE, STUDIO) as channels,
        gateway.GatewayClient(
            discord.token, intents=intents, url=discord.url
        ) as client,
    ):
        discord.voice = channels
        dispatcher = listeners.Dispatcher()
        town = Town(discord, channels, client, dispatcher)
        pump = asyncio.create_task(_hand_on(town))
        try:
            yield town
        finally:
            pump.cancel()
            await asyncio.wait([pump])


async def _hand_on(town: Town) -> None:
    loop = asyncio.get_running_loop()
    async for event in town.client:
        loop.call_later(town.lag, town.dispatcher.dispatch, event)


def visit(
    server: fake_discord.FakeVoice, user_id: int = ADA
) -> voice.VoiceClient:
    """Returns somebody who can go into the call of a voice server."""
    return voice.VoiceClient(
        voice.VoiceSession(
            guild_id=models.Snowflake(GUILD),
            channel_id=models.Snowflake(server.channel_id),
            user_id=models.Snowflake(user_id),
            session_id=f"session-{user_id}",
            token=models.Secret(server.token),
            endpoint=server.url,
        )
    )


@contextlib.asynccontextmanager
async def two_people(
    server: fake_discord.FakeVoice,
) -> AsyncGenerator[tuple[voice.VoiceClient, voice.VoiceClient]]:
    """A call in which both can speak: the bot and Ada."""
    async with (
        asyncio.timeout(20),
        visit(server, BOT) as call,
        visit(server) as ada,
    ):
        await call.wait_until_encrypted()
        await ada.wait_until_encrypted()
        yield call, ada


@contextlib.asynccontextmanager
async def listening(call: voice.VoiceClient) -> AsyncGenerator[list[bytes]]:
    """Collects what somebody hears, with the silence."""
    heard: list[bytes] = []

    async def listen() -> None:
        async for packet in call:
            heard.append(packet.opus)

    task = asyncio.create_task(listen())
    try:
        yield heard
    finally:
        task.cancel()
        await asyncio.wait([task])


class Sound:
    """Frames that look like Opus, and a note about each step.

    The first byte of a frame says how long it lasts. With one of the
    letters b, e, f, h, l and x, that is 20 ms.
    """

    def __init__(self, count: int | None = 5, name: str = "hum") -> None:
        """Prepares so many frames. `None` never ends, as a radio."""
        self.frames = [] if count is None else self.name_all(name, count)
        self.notes: list[str] = []
        self._name = name
        self._count = count

    @staticmethod
    def name_all(name: str, count: int) -> list[bytes]:
        """Returns what the frames look like."""
        return [f"{name} {number}".encode() for number in range(count)]

    async def play(self) -> AsyncGenerator[bytes]:
        """Yields the frames, and notes the beginning and the end."""
        self.notes.append("starts")
        number = 0
        try:
            while self._count is None or number < self._count:
                yield f"{self._name} {number}".encode()
                number += 1
            self.notes.append("complete")
        finally:
            await asyncio.sleep(0)
            self.notes.append("closed")


def without_silence(heard: list[bytes]) -> list[bytes]:
    """Leaves out the silence after each sound."""
    return [frame for frame in heard if frame != fake_discord.SILENCE]


async def pass_time(server: fake_discord.FakeVoice, count: int = 5) -> None:
    """Waits for some heartbeats, to give wrong things time to happen.

    The server must have a short `heartbeat_interval` before anybody
    joins.
    """
    beat = fake_discord.VoiceOpcode.HEARTBEAT
    caller = server.find(BOT)
    wanted = len(caller.payloads(beat)) + count
    await fake_discord.until(lambda: len(caller.payloads(beat)) >= wanted)


async def wait_for_the_end() -> None:
    """Waits until every thread and task of a call has ended."""
    await fake_discord.until(
        lambda: (
            not [
                each for each in threading.enumerate() if "phobos" in each.name
            ]
        )
    )
    await fake_discord.until(lambda: len(asyncio.all_tasks()) == 1)
