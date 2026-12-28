"""Files come from Discord only, never with the token, never too large."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from fake_discord import files as fake_files
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful
from phobos.restful import downloads

CAT = bytes(range(256)) * 40
PATH = "/attachments/1/2/cat.png"


@pytest.fixture
async def files(monkeypatch) -> AsyncIterator[fake_files.FakeFiles]:
    async with fake_files.FakeFiles() as server:
        monkeypatch.setattr(
            downloads, "ORIGINS", downloads.ORIGINS | {server.url}
        )
        server.files[PATH] = CAT
        yield server


@pytest.fixture
async def rest() -> AsyncIterator[restful.RESTClient]:
    async with restful.RESTClient(fake_rest.TOKEN) as client:
        yield client


async def test_a_file_arrives_whole(files, rest) -> None:
    query = "?ex=6a&is=5b&hm=0c&"

    assert await rest.download(files.url + PATH + query) == CAT

    assert files.asked == [PATH + query]


async def test_nobody_learns_who_asks(files) -> None:
    async with fake_rest.FakeREST() as discord:
        client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
        async with client:
            await client.show_typing(1)
            await client.download(files.url + PATH)
        api = discord.calls[0].headers

    (sent,) = files.headers
    # The API gets both of these, so the client surely has them.
    assert fake_rest.TOKEN in api["Authorization"]
    assert "Authorization" not in sent
    assert sent["User-Agent"] != api["User-Agent"]
    assert "Cookie" not in sent
    assert fake_rest.TOKEN not in str(sent)


async def test_a_cookie_of_the_api_stays_there(files, rest) -> None:
    session = rest._transport._connections.session
    session.cookie_jar.update_cookies({"who": "phobos"})

    await rest.download(files.url + PATH)

    assert "Cookie" not in files.headers[0]


@pytest.mark.parametrize(
    "url",
    [
        "http://cdn.discordapp.com/emojis/1.webp",
        "https://example.com/cat.png",
        "https://discord.com/api/v10/users/@me",
        "https://cdn.discordapp.com.example.com/cat.png",
        "https://example.com/https://cdn.discordapp.com/cat.png",
        "https://cdn.discordapp.com@example.com/cat.png",
        "https://ada:secret@cdn.discordapp.com/cat.png",
        "https://cdn.discordapp.com:8443/cat.png",
        "https://cdn.discordapp.com\\@example.com/cat.png",
        "https://127.0.0.1/cat.png",
        "file:///etc/passwd",
        "//cdn.discordapp.com/cat.png",
        "/attachments/1/2/cat.png",
        "cat.png",
        b"https://cdn.discordapp.com/cat.png",
        5,
    ],
)
async def test_nothing_is_loaded_from_another_place(url, rest) -> None:
    with pytest.raises(ValueError, match="no file on Discord") as caught:
        await rest.download(url)

    assert "cat.png" not in str(caught.value)


@pytest.mark.parametrize("url", [None, ""])
async def test_somebody_without_a_picture_has_no_address(url, rest) -> None:
    with pytest.raises(ValueError, match="nobody has uploaded a picture"):
        await rest.download(url)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
async def test_it_does_not_follow_to_another_place(
    status, files, rest
) -> None:
    async with fake_files.FakeFiles() as other:
        other.files["/cat.png"] = CAT
        files.status = status
        files.leads_to = f"{other.url}/cat.png"

        with pytest.raises(errors.HTTPError, match="does not go there"):
            await rest.download(files.url + PATH)

        assert other.asked == []


async def test_a_file_that_is_too_large_is_not_even_started(
    files, rest
) -> None:
    files.stops_after = 0

    with pytest.raises(errors.PayloadTooLargeError, match="10,240 bytes"):
        await rest.download(files.url + PATH, most=len(CAT) - 1)


async def test_the_limit_holds_when_the_server_does_not_say_the_size(
    files, rest
) -> None:
    files.says_size = False
    files.stops_after = 4096

    # The rest never comes. So this ends only if somebody counts.
    async with asyncio.timeout(10):
        with pytest.raises(errors.PayloadTooLargeError, match="4,000 bytes"):
            await rest.download(files.url + PATH, most=4000)


@pytest.mark.parametrize("says_size", [True, False])
async def test_a_file_may_be_just_as_large_as_the_limit(
    says_size, files, rest
) -> None:
    files.says_size = says_size

    assert await rest.download(files.url + PATH, most=len(CAT)) == CAT


@pytest.mark.parametrize("most", [0, -1])
async def test_the_limit_must_let_something_through(most, files, rest) -> None:
    with pytest.raises(ValueError, match="above 0"):
        await rest.download(files.url + PATH, most=most)

    assert files.asked == []


def test_most_files_fit_without_a_limit_of_your_own() -> None:
    # Everybody can upload 20 MiB, says the reference of Discord.
    assert downloads.MOST > 20 * 1024 * 1024


@pytest.mark.parametrize("folder", ["attachments", "ephemeral-attachments"])
@pytest.mark.parametrize(
    ("status", "kind"),
    [(403, errors.ForbiddenError), (404, errors.NotFoundError)],
)
async def test_an_old_address_says_how_to_get_a_new_one(
    folder, status, kind, files, rest
) -> None:
    files.status = status

    with pytest.raises(kind, match=r"message\.fetch\(\)") as caught:
        await rest.download(f"{files.url}/{folder}/1/2/private.png?hm=key")

    # The name can be private, and the end works like a key.
    assert "private.png" not in str(caught.value)
    assert "hm=key" not in str(caught.value)
    assert f"/{folder}/..." in str(caught.value)


async def test_a_deleted_emoji_gets_no_advice_about_messages(
    files, rest
) -> None:
    with pytest.raises(errors.NotFoundError) as caught:
        await rest.download(f"{files.url}/emojis/5.webp")

    assert "message.fetch" not in str(caught.value)


async def test_trouble_at_discord_is_named(files, rest) -> None:
    files.status = 503

    with pytest.raises(errors.ServerError):
        await rest.download(files.url + PATH)


async def test_a_connection_that_breaks_gives_no_half_of_a_file(
    files, rest
) -> None:
    files.stops_after = 4096
    files.breaks = True

    with pytest.raises(errors.UnreachableError, match="connection") as caught:
        await rest.download(files.url + PATH)

    # An error of aiohttp can show the whole address.
    assert "cat.png" not in str(caught.value)
    assert caught.value.__context__ is None


async def test_it_can_be_cancelled_in_the_middle(files, rest) -> None:
    files.stops_after = 4096
    loading = asyncio.create_task(rest.download(files.url + PATH))
    async with asyncio.timeout(10):
        await files.stopped.wait()

    loading.cancel()
    await asyncio.wait([loading], timeout=10)

    assert loading.cancelled()
    # The connections still work, for this and for the API.
    files.stops_after = None
    assert await rest.download(files.url + PATH) == CAT


async def test_many_files_do_not_wait_for_each_other(files, rest) -> None:
    files.stops_after = 4096
    slow = asyncio.create_task(rest.download(files.url + PATH))
    async with asyncio.timeout(10):
        await files.stopped.wait()
        files.stops_after = None
        assert await rest.download(files.url + PATH) == CAT
        assert not slow.done()
        files.go.set()
        assert await slow == CAT


async def test_a_closed_client_loads_nothing(files) -> None:
    client = restful.RESTClient(fake_rest.TOKEN)

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await client.download(files.url + PATH)


async def test_an_attachment_and_an_emoji_load_through_the_client(
    files, rest, tmp_path
) -> None:
    raw = f'{{"id": "2", "url": "{files.url}{PATH}"}}'.encode()
    attachment = models.decode(raw, models.Attachment, client=rest)

    assert await attachment.read() == CAT
    await attachment.save(tmp_path / "mine.png")

    assert (tmp_path / "mine.png").read_bytes() == CAT
