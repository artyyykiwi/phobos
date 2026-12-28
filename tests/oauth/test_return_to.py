"""Where somebody goes after the login, and what strangers try there."""

from collections.abc import AsyncIterator

import pytest

from fake_discord import rest as fake_rest
from oauth import websites
from phobos import oauth


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def website(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[oauth.WebLogin]:
    async with websites.make_client(discord.url) as client:
        yield oauth.WebLogin(client, key=websites.KEY)


@pytest.fixture
def visitor() -> websites.Browser:
    return websites.Browser()


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/settings?tab=2&next=https://example.com#top",
        "/search?q=a b",
        "/é/🦊",
        '/"quotes"',
        "/a//b",
        "/%5Cevil.com",
        f"/{'a' * 270}",
        f"/{'é' * 135}",
    ],
)
async def test_a_path_on_the_website_is_kept(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    path: str,
) -> None:
    query = discord.oauth.press(visitor.open(website, path))

    done = await website.finish(visitor.header, query)

    assert oauth.is_safe_path(path)
    assert done.return_to == path


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "settings",
        "?a=1",
        "@evil.com",
        "//evil.com",
        "///evil.com",
        "/\\evil.com",
        "\\\\evil.com",
        "/a\\..\\..\\evil.com",
        "https://evil.com",
        "https:/evil.com",
        "javascript:alert(1)",
        " //evil.com",
        "/\t/evil.com",
        "/\n/evil.com",
        "/\r\nSet-Cookie: a=1",
        "/\x00",
        "/\x7f/evil.com",
        "/\u2028",
        "/\u202emoc.live",
        "/\ud800",
    ],
)
async def test_a_trick_leads_to_the_first_page(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    path: str | None,
) -> None:
    query = discord.oauth.press(visitor.open(website, path))

    done = await website.finish(visitor.header, query)

    assert done.return_to == "/"


@pytest.mark.parametrize("sign", ["a", "é", "🦊", '"', " "])
async def test_a_very_long_path_becomes_the_first_page(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    sign: str,
) -> None:
    query = discord.oauth.press(visitor.open(website, f"/{sign * 5000}"))

    done = await website.finish(visitor.header, query)

    assert done.return_to == "/"


@pytest.mark.parametrize("sign", ["a", "é", "🦊", '"'])
def test_no_path_makes_the_cookie_too_long(sign: str) -> None:
    # Web servers take a header of about 8190 bytes. This leaves room
    # for six logins, a session and many cookies of the website itself.
    website = websites.build()
    header = websites.write(dict.fromkeys(websites.PLACES[1:], "x"))

    for length in range(0, 1000, 3):
        begun = website.start(header, return_to=f"/{sign * length}")
        (cookie,) = begun.cookies
        assert len(f"{cookie.name}={cookie.value}; ".encode()) < 550
