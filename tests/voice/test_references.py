"""Files that name other files, such as playlists. Only one may open.

Somebody else may have written the file that a bot plays.
"""

import asyncio
import contextlib
import os
import pathlib
import struct
import sys

import pytest

from phobos import audio
from voice import test_audio

HLS = (
    "#EXTM3U\n#EXT-X-TARGETDURATION:9\n{key}#EXTINF:9,\n{address}\n"
    "#EXT-X-ENDLIST\n"
)

PNG = b"\x89PNG\r\n\x1a\n" + bytes(200)

# The first block of a film of a camera. The rest is in other files.
MLV = struct.pack(
    "<4sI8sQHHIHHIIII", b"MLVI", 52, b"v2.0", 1, 0, 3, 0, 1, 1, 0, 0, 25, 1
)


def write_list(address: str, key: str = "") -> bytes:
    """Returns a playlist as on a website."""
    return HLS.format(address=address, key=key).encode()


async def read(source: object) -> list[bytes]:
    """Returns all frames of a sound."""
    return [frame async for frame in audio.open_file(source)]


async def is_opened(trap: pathlib.Path, work: asyncio.Task[object]) -> bool:
    """Whether the work opens this pipe. It lets the work go on then."""
    was_opened = False
    while not work.done():
        # This fails as long as nobody has the other end.
        with contextlib.suppress(OSError):
            os.close(os.open(trap, os.O_WRONLY | os.O_NONBLOCK))
            was_opened = True
        await asyncio.sleep(0.001)
    return was_opened


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no pipes with a path"
)
@pytest.mark.parametrize("way", ["path", "text", "open file"])
@pytest.mark.parametrize(
    ("name", "data", "neighbour"),
    [
        # An ending promises nothing. FFmpeg looks at the content.
        ("a.mp3", b"ffconcat version 1.0\nfile 'b.mp3'\n", "b.mp3"),
        ("a.png", b"ffconcat version 1.0\nfile 'b.mp3'\n", "b.mp3"),
        ("a.m3u8", write_list("b.mp3"), "b.mp3"),
        ("a.m3u8", write_list("../up/b.mp3"), "b.mp3"),
        (
            "a.m3u8",
            write_list("c.mp3", '#EXT-X-KEY:METHOD=AES-128,URI="b.mp3"\n'),
            "b.mp3",
        ),
        (
            "a.m3u8",
            b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nb.m3u8\n",
            "b.m3u8",
        ),
        ("a.idx", b"# VobSub index file, v7\nid: en, index: 0\n", "a.sub"),
        ("a%d.png", PNG, "a1.png"),
        ("a.mlv", MLV, "a.m00"),
    ],
    ids=[
        "list of files",
        "list with another ending",
        "HLS",
        "HLS with a way out",
        "HLS with a key",
        "HLS with a list of lists",
        "subtitles",
        "numbered pictures",
        "film in parts",
    ],
)
async def test_a_file_opens_no_other_one(
    tmp_path, name, data, neighbour, way
) -> None:
    folder = tmp_path / "up"
    folder.mkdir()
    path = folder / name
    path.write_bytes(data)
    trap = folder / neighbour
    os.mkfifo(trap)

    source = {"path": path, "text": str(path)}.get(way) or path.open("rb")
    async with asyncio.timeout(20):
        work = asyncio.create_task(read(source))
        assert not await is_opened(trap, work)
    with pytest.raises(ValueError, match="no sound"):
        work.result()


@pytest.mark.parametrize("way", ["path", "open file"])
async def test_a_playlist_with_the_whole_path_plays_nothing(
    tmp_path, way
) -> None:
    secret = test_audio.write_mp3(tmp_path / "secret.mp3")
    for address in (secret, secret.as_uri(), f"file:{secret}"):
        path = tmp_path / "list.m3u8"
        path.write_bytes(write_list(str(address)))
        with pytest.raises(ValueError, match="playlists do not work"):
            await read(path if way == "path" else path.open("rb"))


async def test_a_path_is_closed_after_a_mistake(tmp_path) -> None:
    path = tmp_path / "a.mp3"
    path.write_bytes(b"ffconcat version 1.0\nfile 'b.mp3'\n")
    sound = audio.open_file(path)
    with pytest.raises(ValueError, match="finds no sound"):
        await anext(sound)
    assert not test_audio.is_open(path)
