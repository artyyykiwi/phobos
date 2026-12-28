"""A website for the owners of servers, who add a bot to them."""

from collections.abc import AsyncIterator
import logging

import pytest

from fake_discord import rest as fake_rest
from oauth import helpers
from oauth import websites
from phobos import errors
from phobos import models
from phobos import oauth
from phobos import permissions

SCOPE = models.OAuth2Scope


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


async def test_somebody_adds_the_bot_to_a_server_of_their_choice(
    discord: fake_rest.FakeREST, website: oauth.WebLogin
) -> None:
    discord.oauth.guild = {"id": "99", "name": "Home"}
    visitor = websites.Browser()

    begun = website.start(
        None,
        return_to="/servers/99",
        scopes=[SCOPE.IDENTIFY, SCOPE.BOT],
        permissions=permissions.Permissions.SEND_MESSAGES,
        guild_id=99,
    )
    visitor.take(begun.cookies)
    done = await website.finish(visitor.header, discord.oauth.press(begun.url))

    [page] = discord.oauth.pages
    assert page["permissions"] == "2048"
    assert page["guild_id"] == "99"
    assert done.token.guild is not None
    assert done.token.guild.id == 99
    assert done.return_to == "/servers/99"


# What the owner of the website reads when a login does not work.


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        ("forgotten", "Cookies of logins: 0, and 0 are good."),
        ("another key", "Cookies of logins: 1, and 0 are good."),
        ("another login", "Cookies of logins: 1, and 1 are good."),
    ],
)
async def test_the_log_says_why_a_login_is_not_from_this_browser(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    caplog: pytest.LogCaptureFixture,
    kind: str,
    text: str,
) -> None:
    # The page tells the visitor to start again, whatever it was.
    visitor = websites.Browser()
    query = discord.oauth.press(visitor.open(website))
    header = visitor.header
    if kind == "forgotten":
        header = None
    elif kind == "another key":
        website = websites.build(key="n" * 43)
    else:
        query["state"] = "x" * 43

    with (
        caplog.at_level(logging.INFO, logger="phobos"),
        pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE),
    ):
        await website.finish(header, query)

    [line] = caplog.messages
    assert text in line
    assert not helpers.find_loud(caplog)  # Everybody can cause it.
    assert query["state"] not in line
