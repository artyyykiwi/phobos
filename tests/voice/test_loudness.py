"""The volume of a file, before it plays and while it plays."""

import asyncio
import pathlib

import numpy
import pytest

import fake_discord
from phobos import audio
from phobos import voice
from voice import test_audio
from voice import tones
from voice import towns


@pytest.fixture
def song(tmp_path) -> pathlib.Path:
    return tones.write_sound(tmp_path / "song.wav", seconds=2, rate=48_000)


async def hear(sound: audio.Sound) -> numpy.ndarray:
    """Returns the samples of the left channel, without the first."""
    frames = [frame async for frame in sound]
    return numpy.concatenate(tones.hear(frames))[4_800:, 0]


def distortion(samples: numpy.ndarray) -> float:
    """Returns how much of the sound is no 440 Hz, from 0 to 1."""
    power = numpy.abs(numpy.fft.rfft(samples[:48_000])) ** 2
    power[:50] = 0
    return float(1 - power[435:446].sum() / power.sum())


@pytest.mark.parametrize("volume", [0, 0.1, 0.5, 1.5, 2])
async def test_a_file_can_be_quieter_and_louder(song, volume) -> None:
    whole = await hear(audio.open_file(song))
    samples = await hear(audio.open_file(song, volume=volume))

    assert len(samples) == len(whole)
    middle = slice(0, 80_000)
    assert tones.loudness(samples[middle]) == pytest.approx(
        tones.loudness(whole[middle]) * volume, rel=0.02, abs=1
    )


async def test_a_quieter_song_ends_where_its_file_ends(tmp_path) -> None:
    # The filters keep a few ms inside, and they must give them back.
    path = tones.write_sound(tmp_path / "tone.wav", seconds=0.99, rate=48_000)
    samples = await hear(audio.open_file(path, volume=0.5))
    loud = numpy.flatnonzero(abs(samples) > 2_500)
    # `hear` drops 4,800. The first 312 are what the encoder needs.
    assert abs(loud[-1] + 4_800 - 312 - 0.99 * 48_000) < 100


async def test_a_loud_file_does_not_crackle(tmp_path) -> None:
    path = tones.write_sound(
        tmp_path / "loud.wav", seconds=2, rate=48_000, height=30_000
    )
    samples = await hear(audio.open_file(path, volume=2))

    # Cutting it off would make 5 % of it noise.
    assert distortion(samples) < 0.001
    assert abs(samples).max() > 30_000


async def test_the_usual_volume_changes_no_byte(song, monkeypatch) -> None:
    whole = [frame async for frame in audio.open_file(song)]
    monkeypatch.setattr(audio, "_Amplifier", None)  # It would fail.
    sound = audio.open_file(song, volume=1)
    sound.volume = 1.0
    assert [frame async for frame in sound] == whole


async def test_the_volume_changes_in_the_middle(song) -> None:
    sound = audio.open_file(song)
    assert sound.volume == 1
    frames = []
    async for frame in sound:
        frames.append(frame)
        if len(frames) == 40:
            sound.volume = 0.25
        elif len(frames) == 70:
            sound.volume = 1

    # A change counts from the next ten frames on.
    samples = [abs(sound).max() for sound in tones.hear(frames)]
    assert len(samples) == 101
    assert min(samples[5:39]) > 9_000
    assert 2_000 < min(samples[52:69]) < max(samples[52:69]) < 3_000
    assert min(samples[82:99]) > 9_000


async def test_joined_files_stay_as_loud_as_they_should_be(tmp_path) -> None:
    first = test_audio.write_mp3(tmp_path / "first.mp3")
    second = test_audio.write_mp3(
        tmp_path / "second.mp3", rate=44_100, channels=1
    )
    both = tmp_path / "both.mp3"
    both.write_bytes(first.read_bytes() + second.read_bytes())

    whole = await hear(audio.open_file(both))
    half = await hear(audio.open_file(both, volume=0.5))

    assert len(half) == len(whole)
    for part in (slice(24_000, 72_000), slice(120_000, 168_000)):
        assert tones.loudness(half[part]) == pytest.approx(
            tones.loudness(whole[part]) / 2, rel=0.02
        )


@pytest.mark.parametrize("volume", [-0.1, 2.01, 50, float("nan")])
async def test_a_wrong_volume_is_explained(song, volume) -> None:
    with pytest.raises(ValueError, match=r"For 50 %, write 0\.5"):
        audio.open_file("nothing.mp3", volume=volume)
    sound = audio.open_file(song)
    with pytest.raises(ValueError, match=r"For 50 %, write 0\.5"):
        sound.volume = volume
    assert sound.volume == 1


async def test_a_call_gets_quieter_while_it_plays(tmp_path) -> None:
    path = tones.write_sound(tmp_path / "long.wav", seconds=20)
    async with (
        fake_discord.FakeVoice() as server,
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
        voice.Player(call) as player,
    ):
        player.add(audio.open_file(path), title="long")
        await fake_discord.until(lambda: len(heard) > 10)
        player.volume = 0.1
        count = len(heard)

        def is_quiet() -> bool:
            return abs(tones.hear(heard)[-1]).max() < 1_500

        async with asyncio.timeout(10):
            while not is_quiet():
                await asyncio.sleep(0.02)
        # What was ready already is heard first, about a second.
        assert 40 < len(heard) - count < 80
