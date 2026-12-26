"""The voice example runs, against a small Discord on this computer."""

import asyncio
import functools
import os
import pathlib
import subprocess
import sys

from examples import voice_alone
import pytest

import fake_discord
from phobos import gateway
from phobos import models
from phobos import voice
from test_audio import hear
from test_audio import write_sound

EXAMPLE = pathlib.Path(__file__).parent.parent / "examples/voice_alone.py"
GUILD, CHANNEL, BOT, FRIEND = 1, 2, 9, 11


@pytest.fixture
def song(tmp_path) -> str:
    return str(write_sound(tmp_path / "song.wav", seconds=0.5))


async def test_a_song_plays_without_a_bot(monkeypatch, song):
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeVoice(CHANNEL) as server,
    ):
        monkeypatch.setenv("DISCORD_TOKEN", discord.token)
        monkeypatch.setattr(
            gateway,
            "GatewayClient",
            functools.partial(gateway.GatewayClient, url=discord.url),
        )
        discord.ready = {"user": {"id": str(BOT), "username": "bot"}}
        program = asyncio.create_task(voice_alone.main(GUILD, CHANNEL, song))
        await fake_discord.until(lambda: wishes(discord) == [str(CHANNEL)])
        await let_in(discord, server)

        async with voice.VoiceClient(friend(server)) as listener:
            sounds = aiter(listener)
            heard = [(await anext(sounds)).opus for _ in range(25)]
            await fake_discord.until(
                lambda: wishes(discord) == [str(CHANNEL), None]
            )
        program.cancel()
        await asyncio.wait([program], timeout=5)

    assert program.cancelled()
    # It is still a tone, and not only something that arrived.
    assert all(abs(sound).max() > 5_000 for sound in hear(heard)[2:])


def wishes(discord) -> list[str | None]:
    """Returns every channel that the program wanted to be in."""
    if not discord.connections:
        return []
    asked = discord.connection.payloads(fake_discord.Opcode.UPDATE_VOICE_STATE)
    return [state["channel_id"] for state in asked]


async def let_in(discord, server) -> None:
    """Sends what Discord sends to a bot that may join."""
    await discord.send(
        "VOICE_STATE_UPDATE",
        {
            "guild_id": str(GUILD),
            "channel_id": str(CHANNEL),
            "user_id": str(BOT),
            "session_id": "abc",
        },
    )
    await discord.send(
        "VOICE_SERVER_UPDATE",
        {
            "guild_id": str(GUILD),
            "token": server.token,
            "endpoint": server.url,
        },
    )


def friend(server) -> voice.VoiceSession:
    return voice.VoiceSession(
        guild_id=models.Snowflake(GUILD),
        channel_id=models.Snowflake(CHANNEL),
        user_id=models.Snowflake(FRIEND),
        session_id="def",
        token=models.Secret(server.token),
        endpoint=server.url,
    )


@pytest.mark.parametrize(
    ("arguments", "code", "text"),
    [
        (["1", "2", "song.mp3"], 1, "Check DISCORD_TOKEN"),
        ([], 2, "guild, channel, file"),
    ],
)
def test_what_is_missing_is_explained_at_once(arguments, code, text):
    environment = {k: v for k, v in os.environ.items() if k != "DISCORD_TOKEN"}
    result = subprocess.run(
        [sys.executable, EXAMPLE, *arguments],
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == code
    assert text in result.stderr
