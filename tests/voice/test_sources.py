"""What is no sound is refused, because others would hear nothing."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
import pathlib

import av
import numpy
import pytest

import fake_discord
from phobos import audio
from phobos.voice.sound import sources
from voice import tones
from voice import towns


def encode(milliseconds: str, **options: str) -> list[bytes]:
    """Returns real Opus frames of another length."""
    encoder = av.CodecContext.create("libopus", "w")
    encoder.sample_rate, encoder.format = 48_000, "s16"
    encoder.layout = "stereo"
    encoder.options = {"frame_duration": milliseconds} | options
    tone = numpy.sin(numpy.arange(48_000) / 20) * 10_000
    sound = av.AudioFrame.from_ndarray(
        tone.astype("<i2").repeat(2).reshape(1, -1),
        format="s16",
        layout="stereo",
    )
    sound.sample_rate = 48_000
    return [bytes(packet) for packet in encoder.encode(sound)]


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"application": "voip"},
        {"application": "lowdelay"},
        {"application": "voip", "b": "12000"},
        {"b": "510000", "vbr": "off"},
    ],
)
def test_every_kind_of_opus_with_20_ms_is_good(options) -> None:
    frames = encode("20", **options)
    assert len(frames) == 50
    for frame in frames:
        sources.check_frame(frame)


@pytest.mark.parametrize("length", ["2.5", "5", "10", "40", "60"])
def test_opus_with_another_length_is_refused(length) -> None:
    # It would play too fast or too slow.
    with pytest.raises(ValueError, match=rf"it lasts {length} ms"):
        sources.check_frame(encode(length)[0])


@pytest.mark.parametrize(
    "frame",
    [
        fake_discord.SILENCE,
        bytearray(fake_discord.SILENCE),
        memoryview(fake_discord.SILENCE),
        b"\x08",  # An empty frame of 20 ms, as in a pause.
        bytes([0b00000_0_01]),  # Two of 10 ms.
        bytes([0b00000_0_10, 1]),  # Two of 10 ms with their own sizes.
        bytes([0b10000_1_11, 8]),  # Eight of 2.5 ms.
        b"\xfc" + bytes(1_275),  # As much as fits.
    ],
)
def test_rare_but_right_frames_are_good(frame) -> None:
    sources.check_frame(frame)


@pytest.mark.parametrize(
    ("frame", "reason"),
    [
        (b"", "It is empty"),
        (bytes(3_840), "It has 3,840 bytes"),
        (b"\xfc" + bytes(1_276), "It has 1,277 bytes"),
        (bytes(960), "it lasts 10 ms"),
        (bytes([0b10000_1_11, 0b11_000111]), "it lasts 17.5 ms"),
        (b"\xff", "it lasts 0 ms"),
        (b"\xfd", "it lasts 40 ms"),
    ],
)
def test_what_is_no_frame_is_explained(frame, reason) -> None:
    with pytest.raises(ValueError, match=reason) as caught:
        sources.check_frame(frame)
    assert "one Opus frame of 20 ms" in str(caught.value)
    assert "audio.open_file" in str(caught.value)


@pytest.mark.parametrize("frame", ["text", 5, None, [1, 2]])
def test_what_is_not_even_bytes_is_explained(frame) -> None:
    with pytest.raises(TypeError, match=r"audio\.open_file") as caught:
        sources.check_frame(frame)
    assert type(frame).__name__ in str(caught.value)


@pytest.fixture
async def server() -> AsyncIterator[fake_discord.FakeVoice]:
    async with fake_discord.FakeVoice() as fake:
        yield fake


async def raw_samples() -> AsyncGenerator[bytes]:
    while True:
        yield bytes(3_840)


async def text() -> AsyncGenerator[str]:
    yield "hum"


async def test_a_call_refuses_what_is_no_opus_and_goes_on(server) -> None:
    async with (
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
    ):
        for source, error in (
            ("song.mp3", TypeError),
            (pathlib.Path("song.mp3"), TypeError),
            (raw_samples, TypeError),
            (iter([b"hum"]), TypeError),
            (text(), TypeError),
            (raw_samples(), ValueError),
        ):
            with pytest.raises(error, match=r"audio\.open_file"):
                await asyncio.wait_for(call.play(source), 5)
        assert not server.sounds
        await call.play(towns.Sound(2).play())
        await fake_discord.until(lambda: len(heard) == 7)


async def test_a_refused_sound_is_closed(server) -> None:
    closed = []

    async def samples() -> AsyncGenerator[bytes]:
        try:
            yield bytes(3_840)
        finally:
            closed.append(True)

    async with towns.two_people(server) as (call, _):
        with pytest.raises(ValueError, match="3,840 bytes"):
            await call.play(samples())
    assert closed


async def test_a_file_of_phobos_is_good(server, tmp_path) -> None:
    path = tones.write_sound(tmp_path / "tone.wav", seconds=0.1)
    async with towns.two_people(server) as (call, _):
        for bitrate in (6_000, 96_000, 510_000):
            await call.play(audio.open_file(path, bitrate=bitrate))
