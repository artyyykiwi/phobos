"""The example with the login runs, against a small Discord."""

from collections.abc import AsyncIterator
import functools
import importlib
import sys

import aiohttp
from aiohttp import web
import pytest

import fake_discord
from fake_discord import oauth as fake_oauth
from phobos import oauth


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        yield server


@pytest.fixture
async def browser(
    discord, monkeypatch
) -> AsyncIterator[aiohttp.ClientSession]:
    """Runs the example, and returns a browser that knows its address."""
    monkeypatch.setenv("DISCORD_CLIENT_ID", f"{fake_oauth.CLIENT_ID}")
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", fake_oauth.SECRET)
    monkeypatch.setenv("COOKIE_KEY", "k" * 43)
    client = functools.partial(oauth.OAuthClient, url=discord.url)
    monkeypatch.setattr(oauth, "OAuthClient", client)
    monkeypatch.delitem(sys.modules, "examples.website", raising=False)
    website = importlib.import_module("examples.website")
    monkeypatch.delitem(sys.modules, "examples.website")
    runner = web.AppRunner(website.website, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "localhost", 0).start()
        home = f"http://localhost:{runner.addresses[0][1]}"
        async with aiohttp.ClientSession(home) as session:
            yield session
    finally:
        await runner.cleanup()


async def read(browser, path: str) -> str:
    async with browser.get(path) as response:
        assert response.status == 200
        return await response.text()


async def open_discord(browser, path: str = "/login") -> str:
    async with browser.get(path, allow_redirects=False) as response:
        assert response.status == 303
        assert response.headers["Cache-Control"] == "no-store"
        return response.headers["Location"]


async def test_somebody_logs_in_and_out(browser, discord) -> None:
    assert "Log in with Discord" in await read(browser, "/")

    page = await open_discord(browser)
    back = discord.oauth.press(page)
    async with browser.get("/callback", params=back) as response:
        assert response.url.path == "/"
        assert "Hello Ada!" in await response.text()
    assert "Hello Ada!" in await read(browser, "/")

    async with browser.post("/logout") as response:
        assert "Log in with Discord" in await response.text()
    assert "Log in with Discord" in await read(browser, "/")


async def test_they_come_back_to_the_page_they_wanted(
    browser, discord
) -> None:
    page = await open_discord(browser, "/login?next=/%3Ftab%3D2")
    back = discord.oauth.press(page)

    async with browser.get("/callback", params=back) as response:
        assert response.url.path_qs == "/?tab=2"


async def test_somebody_presses_cancel(browser, discord) -> None:
    back = discord.oauth.press(await open_discord(browser), cancel=True)

    async with browser.get("/callback", params=back) as response:
        assert response.status == 400
        assert "did not allow" in await response.text()


async def test_a_login_that_fails_never_leads_in_a_circle(
    browser, discord
) -> None:
    back = discord.oauth.press(await open_discord(browser))
    async with browser.get("/callback", params=back):
        pass
    cancelled = discord.oauth.press(await open_discord(browser), cancel=True)

    # They still have a session. But a page that sends them to `/login`,
    # because their token is dead, must not get them back by itself.
    for query, text in (
        (back, "did not start in this browser"),
        (cancelled, "did not allow"),
    ):
        async with browser.get(
            "/callback", params=query, allow_redirects=False
        ) as response:
            assert response.status == 400
            page = await response.text()
        assert text in page
        assert '<a href="/">' in page
    assert "Hello Ada!" in await read(browser, "/")


async def test_a_name_cannot_change_the_page(browser, discord) -> None:
    user = fake_oauth.ada() | {"global_name": "<script>"}
    back = discord.oauth.press(await open_discord(browser), user=user)

    async with browser.get("/callback", params=back) as response:
        assert "Hello &lt;script&gt;!" in await response.text()
