"""A pause works at once, and nothing gets lost in it."""

import asyncio
from collections.abc import AsyncIterator
import time

import pytest

import fake_discord
from phobos import errors
from phobos.voice import threads
from phobos.voice.sound import players
from phobos.voice.sound import tracks
from voice import towns

SILENCE = fake_discord.SILENCE


@pytest.fixture
async def server() -> AsyncIterator[fake_discord.FakeVoice]:
    async with fake_discord.FakeVoice() as fake:
        fake.heartbeat_interval = 0.05  # So `pass_time` is quick.
        yield fake


@pytest.fixture(autouse=True)
async def nothing_is_left() -> AsyncIterator[None]:
    yield
    await towns.wait_for_the_end()


def speaking(server) -> list[int]:
    said = server.find(towns.BOT).payloads(fake_discord.VoiceOpcode.SPEAKING)
    return [each["speaking"] for each in said]


async def test_a_pause_acts_at_once_and_loses_nothing(server) -> None:
    sound = towns.Sound(60)
    async with (
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
    ):
        music = asyncio.create_task(call.play(sound.play()))
        await fake_discord.until(lambda: len(heard) > 3)
        assert not call.is_paused
        call.pause()
        assert call.is_paused
        count = len(server.sounds)
        await fake_discord.until(lambda: heard[-5:] == [SILENCE] * 5)
        # A second of sound is ready, and none of it comes out.
        assert "complete" not in sound.notes
        assert len(server.sounds) - 5 <= count + 2
        await towns.pass_time(server)
        assert heard[-6:-5] != [SILENCE]
        assert len(heard) == len(server.sounds) <= count + 7
        assert not music.done()

        call.resume()
        assert not call.is_paused
        await music
        await fake_discord.until(lambda: len(heard) == 60 + 10)

    assert towns.without_silence(heard) == sound.name_all("hum", 60)
    assert sound.notes == ["starts", "complete", "closed"]


async def test_the_microphone_is_off_in_a_pause(server) -> None:
    async with towns.two_people(server) as (call, _):
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: len(server.sounds) > 3)
        call.pause()
        await fake_discord.until(lambda: speaking(server) == [1, 0])
        assert [each.payload for each in server.sounds[-5:]] == [SILENCE] * 5

        # The fake finds a sound without Speaking only at the first one.
        call.resume()
        count = len(server.sounds)
        await fake_discord.until(lambda: len(server.sounds) > count)
        assert speaking(server) == [1, 0, 1]
        music.cancel()
        await fake_discord.until(lambda: speaking(server) == [1, 0, 1, 0])


async def test_a_pause_before_play_holds_the_first_sound(server) -> None:
    async with (
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
    ):
        call.pause()
        music = asyncio.create_task(call.play(towns.Sound(3).play()))
        await towns.pass_time(server)
        assert not server.sounds
        assert not speaking(server)

        call.resume()
        await music
        await fake_discord.until(lambda: len(heard) == 8)

    assert towns.without_silence(heard) == [b"hum 0", b"hum 1", b"hum 2"]


async def test_twice_the_same_word_changes_nothing(server) -> None:
    async with towns.two_people(server) as (call, _):
        call.resume()
        assert not call.is_paused
        music = asyncio.create_task(call.play(towns.Sound(20).play()))
        await fake_discord.until(lambda: server.sounds)
        call.pause()
        call.pause()
        await fake_discord.until(lambda: speaking(server) == [1, 0])
        call.resume()
        call.resume()
        await asyncio.wait_for(music, 5)


async def test_a_short_pause_that_is_over_at_once_makes_no_gap(server) -> None:
    async with towns.two_people(server) as (call, _):
        music = asyncio.create_task(call.play(towns.Sound(20).play()))
        await fake_discord.until(lambda: len(server.sounds) > 3)
        for _ in range(50):
            call.pause()
            call.resume()
        await music

    silent = [sound.payload for sound in server.sounds].count(SILENCE)
    assert silent <= 5 + 5


async def test_after_a_pause_the_sound_does_not_hurry(
    server, caplog, monkeypatch
) -> None:
    monkeypatch.setattr(players, "_holes", players.HoleLog())
    server.heartbeat_interval = 10  # It must survive the block below.
    async with towns.two_people(server) as (call, _):
        music = asyncio.create_task(call.play(towns.Sound(30).play()))
        await fake_discord.until(lambda: len(server.sounds) > 3)
        call.pause()
        # What blocks the program now makes no hole, because nobody
        # waits for a sound.
        time.sleep(0.3)  # noqa: ASYNC251 - the block is the test.
        await fake_discord.until(lambda: speaking(server) == [1, 0])
        start = time.monotonic()
        await fake_discord.until(lambda: time.monotonic() > start + 0.3)
        count = len(server.sounds)
        call.resume()
        await music

    times = [sound.at for sound in server.sounds[count:]]
    assert times[10] - times[0] > 0.1  # All at once takes a few ms.
    assert "seconds late" not in caplog.text


async def test_a_song_can_be_stopped_in_a_pause(server) -> None:
    sound = towns.Sound(None)
    async with (
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
    ):
        music = asyncio.create_task(call.play(sound.play()))
        await fake_discord.until(lambda: len(heard) > 3)
        call.pause()
        await fake_discord.until(lambda: speaking(server) == [1, 0])
        music.cancel()
        await asyncio.wait([music], timeout=5)
        assert sound.notes == ["starts", "closed"]

        # The next one waits too, until somebody ends the pause.
        assert call.is_paused
        count = len(server.sounds)
        bell = asyncio.create_task(call.play(towns.Sound(3, "bell").play()))
        await towns.pass_time(server)
        assert len(server.sounds) == count
        call.resume()
        await asyncio.wait_for(bell, 5)
        await fake_discord.until(lambda: len(heard) == count + 8)

    assert heard[count:][:3] == [b"bell 0", b"bell 1", b"bell 2"]


async def test_a_song_that_was_read_to_its_end_still_waits(server) -> None:
    # All of its frames are ready, and nobody has heard them.
    sound = towns.Sound(20)
    async with towns.two_people(server) as (call, _):
        call.pause()
        music = asyncio.create_task(call.play(sound.play()))
        await fake_discord.until(lambda: "closed" in sound.notes)
        await towns.pass_time(server)
        assert not music.done()
        call.resume()
        await asyncio.wait_for(music, 5)

    assert len(server.sounds) == 25


async def test_a_pause_while_nobody_is_there(server) -> None:
    async with towns.visit(server, towns.BOT) as call:
        music = asyncio.create_task(call.play(towns.Sound(20).play()))
        await fake_discord.until(lambda: server.callers)
        call.pause()
        async with towns.visit(server) as ada:
            await asyncio.wait_for(call.wait_until_encrypted(), 5)
            await asyncio.wait_for(ada.wait_until_encrypted(), 5)
            await towns.pass_time(server)
            assert not server.sounds
        # The code goes a moment after the person, and the old keys go a
        # moment after the code. Discord sends one message for each.
        await fake_discord.until(lambda: call.privacy_code is None)
        await towns.pass_time(server)
        assert not call.members

        # Without keys, the end of the pause changes nothing.
        call.resume()
        await towns.pass_time(server)
        assert not server.sounds
        assert not music.done()
        async with (
            towns.visit(server) as ada,
            towns.listening(ada) as heard,
        ):
            await asyncio.wait_for(music, 5)
            await fake_discord.until(lambda: len(heard) == 25)

    assert towns.without_silence(heard) == towns.Sound.name_all("hum", 20)


async def test_no_sound_leaves_when_the_keys_go_away_in_a_pause(
    server,
) -> None:
    async with towns.two_people(server) as (call, _):
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: len(server.sounds) > 3)
        call.pause()
        await fake_discord.until(lambda: speaking(server) == [1, 0])
        await server.downgrade()
        await fake_discord.until(lambda: call.privacy_code is None)
        count = len(server.sounds)
        call.resume()
        await towns.pass_time(server)
        assert len(server.sounds) == count

        await server.upgrade()
        await fake_discord.until(lambda: len(server.sounds) > count + 5)
        music.cancel()


async def test_the_end_of_the_call_ends_a_pause(server) -> None:
    sound = towns.Sound(None)
    async with towns.two_people(server) as (call, _):
        music = asyncio.create_task(call.play(sound.play()))
        await fake_discord.until(lambda: len(server.sounds) > 3)
        call.pause()
        await server.find(towns.BOT).close(4014)
        with pytest.raises(errors.VoiceClosedError):
            await asyncio.wait_for(music, 5)

        assert sound.notes == ["starts", "closed"]
        assert not call.is_paused
        for change in (call.pause, call.resume):
            with pytest.raises(errors.VoiceClosedError):
                change()
        assert not call.is_paused


async def test_leaving_ends_a_pause(server) -> None:
    async with towns.two_people(server) as (call, _):
        call.pause()
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await towns.pass_time(server, 1)

    with pytest.raises(errors.NotConnectedError):
        await asyncio.wait_for(music, 5)
    assert not call.is_paused


async def test_pausing_needs_a_call(server) -> None:
    call = towns.visit(server, towns.BOT)
    for change in (call.pause, call.resume):
        with pytest.raises(errors.NotConnectedError):
            change()
    async with call:
        pass
    for change in (call.pause, call.resume):
        with pytest.raises(errors.NotConnectedError):
            change()


async def test_a_pause_may_end_while_the_microphone_turns_off() -> None:
    # Turning it off needs a moment. The word that it goes on must not
    # get lost in it, or the song would stay silent for ever.
    loop = threads.Loop(asyncio.get_running_loop())
    track = tracks.Track(user=loop, voice=loop, is_paused=False)
    waiting = asyncio.Queue[tracks.Track]()
    sent: list[bytes] = []
    keys = asyncio.Event()
    keys.set()

    def send(frame: bytes) -> None:
        sent.append(frame)
        if len(sent) == 1:
            track.hold(True)

    async def speak(is_on: bool) -> None:
        if not is_on:
            track.hold(False)

    player = players.TrackPlayer(waiting, keys=keys, send=send, speak=speak)
    job = asyncio.create_task(player.run())
    waiting.put_nowait(track)
    await asyncio.wait_for(track.play(towns.Sound(3).play()), 5)
    job.cancel()
    await asyncio.wait([job])

    assert towns.without_silence(sent) == [b"hum 0", b"hum 1", b"hum 2"]
