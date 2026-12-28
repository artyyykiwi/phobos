"""Files of messages and emojis, and how they get to the disk."""

import asyncio
import inspect
import pathlib
import threading

import pytest

from phobos import errors
from phobos import models
from phobos import restful
from phobos.models.basics import files

URL = "https://cdn.discordapp.com/attachments/1/2/cat.png"


@pytest.fixture
def attachment(client) -> models.Attachment:
    client.answer = b"cat"
    return models.connect(
        models.Attachment(
            id=models.Snowflake(2),
            filename="../../evil.png",
            url=URL,
        ),
        client,
    )


async def test_an_attachment_is_read_from_its_address(
    client, attachment
) -> None:
    assert await attachment.read() == b"cat"
    assert client.last == ("download", URL, {"most": files.MOST})

    await attachment.read(most=5)
    assert client.last == ("download", URL, {"most": 5})


def test_the_limit_is_the_same_everywhere() -> None:
    call = inspect.signature(restful.RESTClient.download)

    assert call.parameters["most"].default == files.MOST


@pytest.mark.parametrize("kind", [str, pathlib.Path])
async def test_a_file_lands_where_you_say_and_nowhere_else(
    kind, client, attachment, tmp_path
) -> None:
    place = tmp_path / "deep" / "mine.png"
    place.parent.mkdir()

    await attachment.save(kind(place), most=5)

    assert client.last == ("download", URL, {"most": 5})
    assert place.read_bytes() == b"cat"
    # Nobody has used the name that a stranger chose.
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == [place]


async def test_an_old_file_is_replaced(attachment, tmp_path) -> None:
    place = tmp_path / "mine.png"
    place.write_bytes(b"an older and much longer file")

    await attachment.save(place)

    assert place.read_bytes() == b"cat"


async def test_a_download_that_fails_leaves_the_old_file(
    client, attachment, tmp_path
) -> None:
    place = tmp_path / "mine.png"
    place.write_bytes(b"old")

    def fail(name: str) -> bytes:
        raise errors.PayloadTooLargeError("too large")

    client.answer = fail

    with pytest.raises(errors.PayloadTooLargeError):
        await attachment.save(place)

    assert place.read_bytes() == b"old"
    assert [*tmp_path.iterdir()] == [place]


@pytest.mark.parametrize("step", ["write_bytes", "replace"])
async def test_a_disk_that_is_full_leaves_nothing_behind(
    step, attachment, tmp_path, monkeypatch
) -> None:
    place = tmp_path / "mine.png"
    place.write_bytes(b"old")
    write = pathlib.Path.write_bytes

    def fail(path: pathlib.Path, *values: object) -> None:
        write(path, b"half")
        raise OSError("No space left on device")

    monkeypatch.setattr(pathlib.Path, step, fail)

    with pytest.raises(OSError, match="No space"):
        await attachment.save(place)

    assert [*tmp_path.iterdir()] == [place]
    assert place.read_bytes() == b"old"


async def test_a_wrong_place_is_an_error_before_anything_is_loaded(
    client, attachment, tmp_path
) -> None:
    with pytest.raises(ValueError, match="is a folder") as caught:
        await attachment.save(tmp_path)
    with pytest.raises(ValueError, match="does not exist"):
        await attachment.save(tmp_path / "missing" / "mine.png")

    assert "evil.png" not in str(caught.value)
    assert client.calls == []


async def test_the_disk_does_not_stop_the_bot(
    attachment, tmp_path, monkeypatch
) -> None:
    threads = list[threading.Thread]()
    write = files.write

    def watch(path: pathlib.Path, data: bytes) -> None:
        threads.append(threading.current_thread())
        write(path, data)

    monkeypatch.setattr(files, "write", watch)

    await attachment.save(tmp_path / "mine.png")

    assert threads
    assert threads[0] is not threading.main_thread()


async def test_a_cancelled_save_writes_nothing(
    client, attachment, tmp_path, monkeypatch
) -> None:
    started = asyncio.Event()

    async def wait(url: str, *, most: int) -> bytes:
        started.set()
        await asyncio.Event().wait()
        return b""

    client.download = wait
    saving = asyncio.create_task(attachment.save(tmp_path / "mine.png"))
    async with asyncio.timeout(10):
        await started.wait()

    saving.cancel()
    await asyncio.wait([saving], timeout=10)

    assert saving.cancelled()
    assert [*tmp_path.iterdir()] == []


async def test_without_a_client_the_error_says_so(tmp_path) -> None:
    attachment = models.Attachment(id=models.Snowflake(2), url=URL)

    with pytest.raises(errors.NotConnectedError, match="Attachment"):
        await attachment.read()


# Emojis.


@pytest.mark.parametrize("kind", [models.Emoji, models.PartialEmoji])
@pytest.mark.parametrize(
    ("animated", "address"),
    [
        (False, "https://cdn.discordapp.com/emojis/7.webp"),
        (True, "https://cdn.discordapp.com/emojis/7.webp?animated=true"),
    ],
)
async def test_an_emoji_has_a_picture(
    kind, animated, address, client, decode
) -> None:
    emoji = decode({"id": "7", "name": "cat", "animated": animated}, kind)
    client.answer = b"cat"

    assert await emoji.read(most=5) == b"cat"

    assert client.last == ("download", address, {"most": 5})


async def test_a_normal_emoji_has_no_picture(client, decode) -> None:
    emoji = decode({"id": None, "name": "🐈"}, models.PartialEmoji)

    with pytest.raises(errors.NotConnectedError, match="a normal emoji"):
        await emoji.read()

    assert client.calls == []


async def test_the_emoji_of_a_reaction_can_be_read(client, read) -> None:
    event = read(
        "MESSAGE_REACTION_ADD",
        {
            "user_id": "1",
            "channel_id": "2",
            "message_id": "3",
            "emoji": {"id": "7", "name": "cat"},
        },
    )
    client.answer = b"cat"

    assert await event.emoji.read() == b"cat"
