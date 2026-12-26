"""Real files, read with the real FFmpeg."""

import asyncio
import contextlib
import os
import pathlib
import subprocess
import sys
import wave

import av
import numpy
import pytest

import fake_discord
from phobos import audio

GIF = bytes.fromhex(
    "47494638396101000100800000000000ffffff21f90401000000002c00000000"
    "010001000002024401003b"
)


def write_sound(
    path: pathlib.Path, *, seconds: float = 1.0, rate: int = 44_100
) -> pathlib.Path:
    """Writes a tone of 440 Hz with one channel."""
    times = numpy.arange(int(seconds * rate)) / rate
    tone = numpy.sin(2 * numpy.pi * 440 * times) * 10_000
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(tone.astype("<i2").tobytes())
    return path


def write_mp3(
    path: pathlib.Path, *, hz: int = 440, rate: int = 48_000, channels: int = 2
) -> pathlib.Path:
    """Writes two seconds of a tone. Only the left channel has it."""
    times = numpy.arange(2 * rate) / rate
    tone = numpy.zeros((2 * rate, channels), "<i2")
    tone[:, 0] = numpy.sin(2 * numpy.pi * hz * times) * 10_000
    sound = av.AudioFrame.from_ndarray(
        tone.reshape(1, -1), layout={1: "mono", 2: "stereo"}[channels]
    )
    sound.sample_rate = rate
    with av.open(path, "w") as file:
        stream = file.add_stream("mp3", rate=rate, layout=sound.layout.name)
        for piece in (sound, None):
            file.mux(stream.encode(piece))
    return path


def pitch(samples: numpy.ndarray) -> int:
    """Finds the loudest tone in one second of one channel."""
    return int(numpy.abs(numpy.fft.rfft(samples[-48_000:])).argmax())


def hear(frames: list[bytes]) -> list[numpy.ndarray]:
    """Decodes every frame, one array of samples for each."""
    decoder = av.CodecContext.create("libopus", "r")
    decoder.sample_rate = 48_000
    decoder.layout = "stereo"
    return [
        sound.to_ndarray().reshape(-1, 2)
        for frame in frames
        for sound in decoder.decode(av.Packet(frame))
    ]


def is_open(path: pathlib.Path) -> bool:
    """Whether this process still holds the file."""
    links = pathlib.Path("/proc/self/fd").iterdir()
    with contextlib.suppress(FileNotFoundError):
        return any(os.path.realpath(link) == str(path) for link in links)
    return is_open(path)  # A file was closed while we looked.


@pytest.fixture
def song(tmp_path) -> pathlib.Path:
    return write_sound(tmp_path / "song.wav", seconds=5)


async def test_a_file_becomes_opus_frames_of_20_ms(tmp_path):
    path = write_sound(tmp_path / "tone.wav", seconds=1.03)

    frames = [frame async for frame in audio.open_file(path)]

    sounds = hear(frames)
    assert {sound.shape for sound in sounds} == {(960, 2)}
    assert 52 <= len(sounds) <= 54  # Opus itself needs a few ms more.
    samples = numpy.concatenate(sounds)[960:48_960, 0]
    assert abs(pitch(samples) - 440) <= 1


async def test_nothing_of_a_song_is_lost(tmp_path):
    # Its length is no multiple of 20 ms. The lower the rate, the more
    # sound waits inside FFmpeg for the end of the file.
    path = write_sound(tmp_path / "tone.wav", seconds=0.99, rate=4_000)

    frames = [frame async for frame in audio.open_file(path)]

    # The first 312 samples are what the encoder needs to start.
    samples = numpy.concatenate(hear(frames))[312:, 0]
    loud = numpy.flatnonzero(abs(samples) > 5_000)
    assert abs(loud[-1] - 0.99 * 48_000) < 100


async def test_both_channels_stay_as_they_are(tmp_path):
    path = write_mp3(tmp_path / "left.mp3")

    frames = [frame async for frame in audio.open_file(path)]

    left, right = numpy.concatenate(hear(frames)).T
    assert abs(left).max() > 5_000
    assert abs(right).max() < 500


async def test_a_damaged_song_goes_on(tmp_path, caplog):
    path = write_mp3(tmp_path / "song.mp3")
    whole = [frame async for frame in audio.open_file(path)]
    assert not caplog.records
    raw = bytearray(path.read_bytes())
    for start in (len(raw) // 3, len(raw) // 2):
        raw[start : start + 200] = bytes(200)
    path.write_bytes(raw)

    rest = [frame async for frame in audio.open_file(path)]

    assert len(whole) - 10 < len(rest) <= len(whole)
    assert rest[-20:] != rest[:20]
    (warning,) = caplog.messages
    assert "song.mp3 is damaged" in warning


@pytest.mark.parametrize(
    "form",
    [
        {},
        {"channels": 1},
        {"rate": 44_100},
    ],
)
async def test_songs_that_were_joined_play_to_the_end(tmp_path, form):
    first = write_mp3(tmp_path / "first.mp3")
    second = write_mp3(tmp_path / "second.mp3", hz=880, **form)
    both = tmp_path / "both.mp3"
    both.write_bytes(first.read_bytes() + second.read_bytes())

    frames = [frame async for frame in audio.open_file(both)]

    assert 198 <= len(frames) <= 206
    samples = numpy.concatenate(hear(frames))[:, 0]
    assert abs(pitch(samples[:72_000]) - 440) <= 1
    assert abs(pitch(samples[:-9_600]) - 880) <= 1


async def test_a_name_may_look_like_a_web_address(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_sound(tmp_path / "Artist: Title.wav")

    assert [frame async for frame in audio.open_file("Artist: Title.wav")]
    with pytest.raises(FileNotFoundError):
        await anext(audio.open_file("http://127.0.0.1:9/song.mp3"))


async def test_a_slow_disk_does_not_stop_the_event_loop(tmp_path):
    song = write_sound(tmp_path / "song.wav", seconds=0.2)
    pipe = tmp_path / "pipe"
    os.mkfifo(pipe)
    first = asyncio.create_task(anext(audio.open_file(pipe)))

    for _ in range(20):
        await asyncio.sleep(0.001)  # This is only possible in a free loop.
    assert not first.done()

    _, frame = await asyncio.gather(
        asyncio.to_thread(pipe.write_bytes, song.read_bytes()), first
    )
    assert frame


async def test_leaving_the_loop_early_frees_the_file(song):
    frames = audio.open_file(song)
    async with contextlib.aclosing(frames):
        async for _ in frames:
            assert is_open(song)
            break

    assert not is_open(song)


async def test_cancelling_in_the_middle_of_the_work_frees_the_file(song):
    async def read() -> None:
        async for _ in audio.open_file(song):
            pass

    for wait in range(0, 20, 2):
        task = asyncio.create_task(read())
        await asyncio.sleep(wait / 1000)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()  # Somebody is in a hurry.
        # The error keeps everything alive that the work still holds.
        with pytest.raises(asyncio.CancelledError) as error:
            await task
        await fake_discord.until(lambda: not is_open(song))
        assert error.value is not None


async def test_what_cannot_be_played_is_explained(tmp_path):
    text, picture = tmp_path / "text.mp3", tmp_path / "picture.gif"
    empty, broken = tmp_path / "empty.ogg", tmp_path / "broken.mp3"
    silent = write_sound(tmp_path / "silent.wav", seconds=0)
    text.write_text("This is no sound. " * 100)
    picture.write_bytes(GIF)
    empty.touch()
    broken.write_bytes(b"\xff\xfb\x94\x64".ljust(384, b"\xff") * 20)

    with pytest.raises(FileNotFoundError, match=r"nothing\.mp3"):
        await anext(audio.open_file(tmp_path / "nothing.mp3"))
    with pytest.raises(ValueError, match=r"text\.mp3"):
        await anext(audio.open_file(text))
    with pytest.raises(ValueError, match=r"picture\.gif has no sound"):
        await anext(audio.open_file(picture))
    with pytest.raises(ValueError, match=r"empty\.ogg"):
        await anext(audio.open_file(empty))
    for path in (broken, silent):
        with pytest.raises(ValueError, match=f"{path.name} has no readable"):
            await anext(audio.open_file(path))
    for path in (picture, broken, silent):
        assert not is_open(path)


def test_a_missing_package_names_the_extra():
    program = "import sys; sys.modules['av'] = None; import phobos.audio"
    result = subprocess.run(
        [sys.executable, "-c", program],
        env={"PYTHONPATH": "src"},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert "phobos.audio needs the package av" in result.stderr
    assert "extra `audio`" in result.stderr
