"""What the log says about a call."""

import asyncio
import re

import pytest

import fake_discord
from phobos import models
from phobos import voice

SESSION_ID = "s3cret-session"


def read(caplog) -> list[tuple[str, str]]:
    """Returns the level and the text of each line about voice."""
    return [
        (record.levelname, record.getMessage())
        for record in caplog.records
        if record.name.startswith("phobos.voice")
    ]


def join(
    server: fake_discord.FakeVoice, user_id: int = 10
) -> voice.VoiceClient:
    return voice.VoiceClient(
        voice.VoiceSession(
            guild_id=models.Snowflake(1),
            channel_id=models.Snowflake(2),
            user_id=models.Snowflake(user_id),
            session_id=SESSION_ID,
            token=models.Secret(server.token),
            endpoint=server.url,
        )
    )


async def test_a_call_says_when_it_starts_and_ends(caplog) -> None:
    caplog.set_level("INFO")
    async with fake_discord.FakeVoice() as server:
        async with asyncio.timeout(10), join(server):
            await fake_discord.until(lambda: read(caplog))

    assert read(caplog) == [
        ("INFO", "Joined the call in channel 2"),
        ("INFO", "Left the call in channel 2"),
    ]


@pytest.mark.parametrize(
    ("code", "level", "reason"),
    [
        (4014, "INFO", "The bot was moved or removed, or it left"),
        (4022, "INFO", "The channel is gone"),
        (4015, "ERROR", "Discord's voice server crashed"),
        (4999, "ERROR", "It gave no reason"),
    ],
)
async def test_a_lost_call_is_an_error_unless_people_ended_it(
    caplog, code, level, reason
) -> None:
    caplog.set_level("INFO")
    async with fake_discord.FakeVoice() as server:
        async with asyncio.timeout(10), join(server):
            await fake_discord.until(lambda: read(caplog))
            await server.find(10).close(code)
            await fake_discord.until(lambda: len(read(caplog)) == 2)

    found, text = read(caplog)[-1]
    assert found == level
    assert text.startswith(
        f"Channel 2: The call is over. Discord closed it with code {code}. "
        f"{reason}"
    )


async def test_debug_shows_how_long_a_heartbeat_takes(caplog) -> None:
    caplog.set_level("DEBUG")
    async with fake_discord.FakeVoice() as server:
        server.heartbeat_interval = 0.2
        async with asyncio.timeout(10), join(server):
            await fake_discord.until(lambda: "heartbeat after" in caplog.text)

    line = r"Channel 2: Discord answered a heartbeat after \d{1,4} ms\n"
    assert re.search(line, caplog.text)


async def test_the_secrets_of_a_call_stay_out_of_the_log(caplog) -> None:
    caplog.set_level("DEBUG")
    async with fake_discord.FakeVoice() as server:
        server.token = "s3cret-token"
        async with asyncio.timeout(10), join(server) as call, join(server, 11):
            await call.wait_until_encrypted()
            keys = [caller.lock.key for caller in server.callers]
            await server.find(10).close(4006)
            await fake_discord.until(lambda: "is over" in caplog.text)

    assert "Joined the call" in caplog.text
    assert "Left the call" in caplog.text
    assert "s3cret" not in caplog.text
    assert len(keys) == 2
    for key in keys:
        for written in (key.hex(), repr(key), repr([*key])):
            assert written not in caplog.text
