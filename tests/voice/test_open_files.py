"""Sounds that are no file on the disk, such as speech in memory."""

import asyncio
import gc
import http.server
import io
import os
import pathlib
import re
import threading

import pytest

import fake_discord
from phobos import audio
from voice import test_audio
from voice import tones


@pytest.fixture
def song(tmp_path) -> pathlib.Path:
    return test_audio.write_mp3(tmp_path / "song.mp3")


async def read(source: object, **options) -> list[bytes]:
    """Returns the frames of what any code may have written."""
    return [frame async for frame in audio.open_file(source, **options)]


class Radio:
    """The least that can be a source. It cannot go back."""

    def __init__(self, data: bytes, *, limit: int = 1_000_000) -> None:
        self._data = io.BytesIO(data)
        self._limit = limit
        self.threads: set[int] = set()

    def read(self, size: int) -> bytes:
        self.threads.add(threading.get_ident())
        return self._data.read(min(size, self._limit))


async def test_bytes_in_memory_play_like_their_file(song) -> None:
    whole = await read(song)
    data = io.BytesIO(song.read_bytes())
    assert await read(data) == whole
    assert data.closed


async def test_an_open_file_plays_and_closes(song) -> None:
    whole = await read(song)
    file = song.open("rb")
    assert await read(file, volume=1) == whole
    assert file.closed


@pytest.mark.parametrize("limit", [7, 1_000_000])
async def test_whatever_has_a_read_plays(song, limit) -> None:
    radio = Radio(song.read_bytes(), limit=limit)
    # Without a way back, FFmpeg cannot know where an MP3 ends exactly.
    assert len(await read(radio)) in (101, 102)
    assert threading.get_ident() not in radio.threads


async def test_a_slow_source_does_not_stop_the_event_loop(song) -> None:
    has_data = threading.Event()

    class Slow(Radio):
        def read(self, size: int) -> bytes:
            has_data.wait(10)
            return super().read(size)

    first = asyncio.create_task(
        anext(audio.open_file(Slow(song.read_bytes())))
    )
    for _ in range(20):
        await asyncio.sleep(0.001)  # This is only possible in a free loop.
    assert not first.done()
    has_data.set()
    assert await asyncio.wait_for(first, 5)


@pytest.mark.parametrize("count", [0, 1])
async def test_a_file_closes_even_if_nobody_plays_it(song, count) -> None:
    file = song.open("rb")
    sound = audio.open_file(file)
    for _ in range(count):
        await anext(sound)
    await sound.aclose()
    assert file.closed
    await sound.aclose()  # A second time changes nothing.
    with pytest.raises(StopAsyncIteration):
        await anext(sound)


async def test_a_forgotten_sound_closes_its_file(song) -> None:
    file = song.open("rb")
    sound = audio.open_file(file)
    await anext(sound)
    gc.disable()  # So nothing helps that is only sometimes there.
    try:
        del sound
        await fake_discord.until(lambda: file.closed)
    finally:
        gc.enable()


async def test_an_error_thrown_into_a_sound_closes_its_file(song) -> None:
    file = song.open("rb")
    sound = audio.open_file(file)
    await anext(sound)
    with pytest.raises(ZeroDivisionError):
        await sound.athrow(ZeroDivisionError())
    assert file.closed


# Mistakes.


@pytest.mark.parametrize(
    ("make", "advice"),
    [
        (pathlib.Path.read_bytes, "Write io.BytesIO(data) around"),
        (lambda path: path.open(encoding="latin-1"), 'open(path, "rb")'),
        (lambda _: 5, "Give it a path"),
        (lambda _: None, "Give it a path"),
        (lambda _: ["song.mp3"], "Give it a path"),
        (lambda _: asyncio.StreamReader(), "Its `read` is async"),
    ],
)
async def test_what_cannot_be_read_is_refused_at_once(
    song, make, advice
) -> None:
    source = make(song)
    with pytest.raises(TypeError) as caught:
        audio.open_file(source)
    assert type(source).__name__ in str(caught.value)
    assert advice in str(caught.value)
    if isinstance(source, io.TextIOBase):
        source.close()


@pytest.mark.parametrize("data", [b"", b"This is no sound. " * 100])
async def test_data_without_a_sound_is_named(data) -> None:
    source = io.BytesIO(data)
    with pytest.raises(ValueError, match="finds no sound in BytesIO"):
        await read(source)
    assert source.closed


async def test_an_open_file_without_a_sound_is_named(tmp_path) -> None:
    path = tmp_path / "text.mp3"
    path.write_text("This is no sound. " * 100, encoding="utf-8")
    # FFmpeg names it too, but only behind this.
    with pytest.raises(ValueError, match=re.escape(f"no sound in {path}.")):
        await read(path.open("rb"))


async def test_a_source_that_breaks_off_is_told(song, caplog) -> None:
    class Broken(Radio):
        def read(self, size: int) -> bytes:
            if data := super().read(min(size, 10_000)):
                return data
            raise TimeoutError("The radio is away.")

    assert len(await read(Broken(song.read_bytes()))) > 90
    assert "Broken is damaged" in caplog.text
    assert "The radio is away." in caplog.text


async def test_a_source_that_breaks_at_once_keeps_its_error() -> None:
    class Broken:
        def read(self, size: int) -> bytes:
            raise TimeoutError(f"No {size} bytes came.")

    with pytest.raises(TimeoutError, match="No 32768 bytes came"):
        await read(Broken())


# A playlist can name addresses and other files.


@pytest.mark.parametrize("has_name", [True, False])
@pytest.mark.parametrize("target", ["http", "file"])
async def test_a_playlist_in_memory_opens_nothing(
    tmp_path, target, has_name
) -> None:
    secret = tones.write_sound(tmp_path / "secret.wav")
    visits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            visits.append(self.path)
            self.send_error(404)

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        address = {
            "http": f"http://127.0.0.1:{server.server_port}/song.ts",
            "file": secret.as_uri(),
        }[target]
        playlist = io.BytesIO(
            "#EXTM3U\n#EXT-X-TARGETDURATION:9\n#EXT-X-MEDIA-SEQUENCE:0\n"
            f"#EXTINF:9,\n{address}\n#EXT-X-ENDLIST\n".encode()
        )
        if has_name:
            # Only then FFmpeg believes that it is a playlist.
            playlist.name = os.fspath(tmp_path / "list.m3u8")
        try:
            with pytest.raises(ValueError, match="finds no sound"):
                await read(playlist)
        finally:
            await asyncio.to_thread(server.shutdown)
            thread.join()
    assert not visits
