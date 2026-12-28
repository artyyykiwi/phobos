"""What the log says about a call."""

import asyncio
from collections.abc import AsyncGenerator
import ctypes
import re
import sys
import time

import pytest

import fake_discord
from phobos import models
from phobos import voice
from phobos.voice.sound import players
from phobos.voice.sound import tracks

SESSION_ID = "s3cret-session"


@pytest.fixture(autouse=True)
def nothing_was_told_yet(monkeypatch) -> None:
    """Forgets the holes of other tests. All calls share one log."""
    monkeypatch.setattr(players, "_holes", players.HoleLog())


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
        (
            4014,
            "INFO",
            "The bot was moved or removed, or it left the channel, or its "
            "main gateway session is gone",
        ),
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


async def beep() -> AsyncGenerator[bytes]:
    """Sound without an end."""
    while True:
        yield b"beep"


async def wait_for_beats(server: fake_discord.FakeVoice, user_id: int) -> None:
    """Waits until more sounds of this person have arrived."""
    count = len(server.heard_from(user_id)) + 3
    await fake_discord.until(lambda: len(server.heard_from(user_id)) > count)


def block_loop(seconds: float) -> None:
    """Stops the event loop of the test, but no other thread."""
    time.sleep(seconds)


def block_python(seconds: float) -> None:
    """Stops all threads, as one long call of a function in C does."""
    if sys.platform == "win32":
        ctypes.PyDLL("kernel32").Sleep(int(seconds * 1_000))
    else:
        ctypes.PyDLL(None).usleep(int(seconds * 1_000_000))


def find_holes(caplog) -> list[str]:
    """Returns every warning about sound that was late."""
    return [
        text
        for level, text in read(caplog)
        if level == "WARNING" and "seconds late" in text
    ]


async def test_what_blocks_all_threads_is_told_once_for_all_calls(
    caplog,
) -> None:
    async with fake_discord.FakeVoice() as server:
        async with (
            asyncio.timeout(10),
            join(server) as call,
            join(server, 11) as other,
        ):
            music = [
                asyncio.create_task(each.play(beep()))
                for each in (call, other)
            ]
            for _ in range(3):
                await wait_for_beats(server, 10)
                await wait_for_beats(server, 11)
                block_python(0.3)
            await fake_discord.until(lambda: find_holes(caplog))
            await wait_for_beats(server, 10)
            await wait_for_beats(server, 11)
            for task in music:
                task.cancel()

    assert len(find_holes(caplog)) == 1


async def test_a_blocked_event_loop_is_told_when_the_sound_runs_out(
    caplog, monkeypatch
) -> None:
    monkeypatch.setattr(tracks, "_FRAMES_AHEAD", 5)
    # Other programs on this computer may delay the sound a little.
    monkeypatch.setattr(players, "_MOST_LATE", 0.4)
    async with fake_discord.FakeVoice() as server:
        async with asyncio.timeout(10), join(server) as call, join(server, 11):
            music = asyncio.create_task(call.play(beep()))
            await wait_for_beats(server, 10)
            block_loop(1)
            await fake_discord.until(lambda: find_holes(caplog))
            music.cancel()

    (line,) = find_holes(caplog)
    found = re.match(r"The sound was (\d\.\d) seconds late", line)
    assert found, line
    assert 0.4 <= float(found[1]) < 3


async def test_pauses_of_the_user_are_no_missed_beat(
    caplog, monkeypatch
) -> None:
    # A busy computer may delay the sound, but never for that long.
    monkeypatch.setattr(players, "_MOST_LATE", 1.0)
    clock = asyncio.get_running_loop().time

    async def radio() -> AsyncGenerator[bytes]:
        yield b"high"
        await asyncio.sleep(1.2)
        yield b"low"

    async with fake_discord.FakeVoice() as server:
        async with asyncio.timeout(20), join(server) as call:
            async with join(server, 11):
                await call.play(radio())
                music = asyncio.create_task(call.play(beep()))
                await asyncio.sleep(0)
                # Nobody has heard anything yet, so this is no hole.
                block_loop(1.2)
                await wait_for_beats(server, 10)
            # Nobody is there, so there are no keys, and the sound waits.
            await fake_discord.until(lambda: not call.members)
            alone = clock()
            await fake_discord.until(lambda: clock() > alone + 1.2)
            async with join(server, 11):
                await wait_for_beats(server, 10)
            music.cancel()

    assert not [line for line in read(caplog) if line[0] != "INFO"]


async def test_a_call_that_starts_without_encryption_says_so_once(
    caplog,
) -> None:
    async with fake_discord.FakeVoice() as server:
        server.version = 0
        async with asyncio.timeout(10), join(server) as call:
            music = asyncio.create_task(call.play(beep()))
            await fake_discord.until(lambda: read(caplog))
            await server.downgrade()  # Discord may say it again.
            caller = server.find(10)
            await fake_discord.until(
                lambda: caller.payloads(
                    fake_discord.VoiceOpcode.TRANSITION_READY
                )
            )
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.05):
                    await call.wait_until_encrypted()
            assert not music.done()
            music.cancel()

        assert not server.sounds
    ((level, text),) = read(caplog)
    assert level == "WARNING"
    assert text.startswith("Channel 2: This call has no end-to-end encryption")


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
