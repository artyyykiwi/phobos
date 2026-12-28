"""Real files, read with the real FFmpeg."""

import asyncio
import contextlib
import errno
import io
import os
import pathlib
import subprocess
import sys

import av
import numpy
import pytest

import fake_discord
from phobos import audio
from voice import tones

GIF = bytes.fromhex(
    "47494638396101000100800000000000ffffff21f90401000000002c00000000"
    "010001000002024401003b"
)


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


def is_open(path: pathlib.Path) -> bool:
    """Whether this process still holds the file."""
    if sys.platform == "win32":
        try:
            path.rename(path)
        except PermissionError:  # Windows moves no file that is open.
            return True
        return False
    wanted = path.stat()
    for number in map(int, os.listdir("/dev/fd")):
        # Another thread may close one while we look.
        with contextlib.suppress(OSError):
            if os.path.samestat(os.fstat(number), wanted):
                return True
    return False


@pytest.fixture
def song(tmp_path) -> pathlib.Path:
    return tones.write_sound(tmp_path / "song.wav", seconds=5)


async def test_a_file_becomes_opus_frames_of_20_ms(tmp_path):
    path = tones.write_sound(tmp_path / "tone.wav", seconds=1.03)

    frames = [frame async for frame in audio.open_file(path)]

    sounds = tones.hear(frames)
    assert {sound.shape for sound in sounds} == {(960, 2)}
    assert 52 <= len(sounds) <= 54  # Opus itself needs a few ms more.
    samples = numpy.concatenate(sounds)[960:48_960, 0]
    assert abs(pitch(samples) - 440) <= 1


async def test_nothing_of_a_song_is_lost(tmp_path):
    # Its length is no multiple of 20 ms. The lower the rate, the more
    # sound waits inside FFmpeg for the end of the file.
    path = tones.write_sound(tmp_path / "tone.wav", seconds=0.99, rate=4_000)

    frames = [frame async for frame in audio.open_file(path)]

    # The first 312 samples are what the encoder needs to start.
    samples = numpy.concatenate(tones.hear(frames))[312:, 0]
    loud = numpy.flatnonzero(abs(samples) > 5_000)
    assert abs(loud[-1] - 0.99 * 48_000) < 100


async def test_both_channels_stay_as_they_are(tmp_path):
    path = write_mp3(tmp_path / "left.mp3")

    frames = [frame async for frame in audio.open_file(path)]

    left, right = numpy.concatenate(tones.hear(frames)).T
    assert abs(left).max() > 5_000
    assert abs(right).max() < 500


@pytest.mark.parametrize("rate", [48_000, 44_100])
@pytest.mark.parametrize("channels", [1, 2])
async def test_a_song_is_as_loud_as_its_file(tmp_path, rate, channels):
    path = tones.write_sound(
        tmp_path / "tone.wav", rate=rate, channels=channels
    )

    frames = [frame async for frame in audio.open_file(path)]

    samples = numpy.concatenate(tones.hear(frames))[4_800:43_200]
    for channel in samples.T:
        wanted = 10_000 / 2**0.5
        assert tones.loudness(channel) == pytest.approx(wanted, rel=0.01)


@pytest.mark.parametrize("height", [32_767, 100])
async def test_one_channel_sounds_like_the_same_sound_in_two(tmp_path, height):
    # So the loudest sound that a file can have is not cut off either.
    one, two = (
        tones.write_sound(
            tmp_path / f"{channels}.wav",
            rate=48_000,
            channels=channels,
            height=height,
        )
        for channels in (1, 2)
    )

    frames = [frame async for frame in audio.open_file(one)]

    assert frames == [frame async for frame in audio.open_file(two)]


async def test_the_bitrate_decides_how_big_the_frames_are(song):
    async def measure(**options: int) -> float:
        frames = [frame async for frame in audio.open_file(song, **options)]
        assert len(tones.hear(frames)) == len(frames)
        assert max(map(len, frames)) < 1_300  # They must fit in a packet.
        return sum(map(len, frames)) * 8 * 50 / len(frames)

    lowest, usual, high, highest = [
        await measure(bitrate=bitrate)
        for bitrate in (6_000, 96_000, 256_000, 510_000)
    ]

    assert lowest < usual < high < highest
    assert high == pytest.approx(256_000, rel=0.2)
    assert await measure() == usual


@pytest.mark.parametrize("bitrate", [96, 0, -96_000, 5_999, 510_001])
def test_a_wrong_bitrate_is_explained_before_anything_opens(bitrate):
    with pytest.raises(ValueError, match="96_000 for 96 kbit/s") as caught:
        audio.open_file("nothing.mp3", bitrate=bitrate)

    assert f"{bitrate:,}" in str(caught.value)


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
    samples = numpy.concatenate(tones.hear(frames))[:, 0]
    assert abs(pitch(samples[:72_000]) - 440) <= 1
    assert abs(pitch(samples[:-9_600]) - 880) <= 1
    first_half, second_half = samples[24_000:72_000], samples[120_000:168_000]
    assert tones.loudness(second_half) == pytest.approx(
        tones.loudness(first_half), rel=0.05
    )


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows no colon in a name"
)
async def test_a_name_may_look_like_a_web_address(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tones.write_sound(tmp_path / "Artist: Title.wav")

    assert [frame async for frame in audio.open_file("Artist: Title.wav")]


async def test_a_web_address_opens_no_connection():
    # Windows says that there can be no such name.
    with pytest.raises((FileNotFoundError, ValueError)):
        await anext(audio.open_file("http://127.0.0.1:9/song.mp3"))


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no pipes with a path"
)
async def test_a_slow_disk_does_not_stop_the_event_loop(tmp_path):
    song = tones.write_sound(tmp_path / "song.wav", seconds=0.2)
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


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no pipes with a path"
)
async def test_a_pipe_plays_all_that_is_in_it_so_far(tmp_path):
    # 4.6 seconds are a bit more than two times what FFmpeg reads at
    # once. So the last part has to come although it is short.
    path = tones.write_sound(tmp_path / "song.wav", rate=8_000, seconds=4.6)
    pipe = tmp_path / "pipe"
    os.mkfifo(pipe)

    async def read_so_far() -> None:
        async with contextlib.aclosing(audio.open_file(pipe)) as frames:
            for _ in range(215):
                await anext(frames)

    reading = asyncio.create_task(read_so_far())
    with await asyncio.to_thread(pipe.open, "wb", buffering=0) as end:
        await asyncio.to_thread(end.write, path.read_bytes())
        await asyncio.wait([reading], timeout=5)
        has_all = reading.done()
    await reading
    assert has_all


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


@pytest.mark.parametrize("kind", ["mp3", "flac", "m4a", "aac", "ogg", "wav"])
async def test_a_download_that_brought_nothing_is_no_sound(tmp_path, kind):
    """FFmpeg looks for the end of some kinds, which is before the start.

    Then the system says "Invalid argument", and names no file.
    """
    song = tmp_path / f"song.{kind}"
    song.touch()

    with pytest.raises(ValueError, match=f"no sound in .*song.{kind}"):
        await anext(audio.open_file(song))
    assert not is_open(song)


async def test_a_disk_that_fails_is_no_wrong_file():
    class Broken(io.BytesIO):
        name = "song.mp3"

        def read(self, size: int | None = -1, /) -> bytes:
            raise OSError(errno.EIO, "The disk is broken")

    with pytest.raises(OSError, match="The disk is broken"):
        await anext(audio.open_file(Broken(b"ID3")))


async def test_what_cannot_be_played_is_explained(tmp_path):
    text, picture = tmp_path / "text.mp3", tmp_path / "picture.gif"
    empty, broken = tmp_path / "empty.ogg", tmp_path / "broken.mp3"
    silent = tones.write_sound(tmp_path / "silent.wav", seconds=0)
    text.write_text("This is no sound. " * 100, encoding="utf-8")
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
        env=os.environ | {"PYTHONPATH": "src"},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert "phobos.audio needs the package av" in result.stderr
    assert "extra `audio`" in result.stderr
