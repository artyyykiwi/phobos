"""A store for one token, and the short way through Discord's page."""

import asyncio
from collections.abc import Collection
import datetime
import logging

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import oauth
from phobos import restful

WEEK = datetime.timedelta(days=7)


class FakeStore:
    """Keeps a token like a database, and fails when a test wants it."""

    def __init__(self, token: models.AccessToken | None) -> None:
        self.token = token
        self.loads = 0
        self.saves = 0
        self.problems: list[Exception] = []
        """What the next calls of `save` raise, one for each."""

        self.is_open = asyncio.Event()
        """Without it, `save` waits before it stores anything."""

        self.is_open.set()

    async def load(self) -> models.AccessToken | None:
        self.loads += 1
        return self.token

    async def save(self, token: models.AccessToken) -> None:
        self.saves += 1
        await self.is_open.wait()
        if self.problems:
            raise self.problems.pop(0)
        self.token = token


def make_client(discord: fake_rest.FakeREST) -> oauth.OAuthClient:
    """Makes a client that knows the secret of the application."""
    return oauth.OAuthClient(
        fake_oauth.CLIENT_ID,
        fake_oauth.SECRET,
        redirect_uri=fake_oauth.REDIRECT,
        url=discord.url,
    )


async def log_in(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    *,
    scopes: Collection[models.OAuth2Scope | str] | None = None,
) -> models.AccessToken:
    """Lets somebody log in, without any trouble."""
    attempt = client.start_login(scopes=scopes)
    return await client.finish_login(attempt, discord.oauth.press(attempt.url))


def leave(
    token: models.AccessToken, left: datetime.timedelta
) -> models.AccessToken:
    """Returns a copy that ends after this time."""
    now = datetime.datetime.now(datetime.UTC)
    return models.replace(token, expires_at=now + left)


async def make_store(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> FakeStore:
    """Has the token of somebody who logged in almost a week ago."""
    token = await log_in(discord, client)
    return FakeStore(leave(token, datetime.timedelta(seconds=30)))


def find_forms(discord: fake_rest.FakeREST, kind: str) -> list[dict[str, str]]:
    """Finds what Discord got to give a token, such as for a refresh."""
    return [
        call.fields
        for call in discord.calls
        if call.path == "/oauth2/token" and call.fields["grant_type"] == kind
    ]


def count_refreshes(discord: fake_rest.FakeREST) -> int:
    return len(find_forms(discord, "refresh_token"))


async def get_name(person: restful.PersonClient) -> str:
    """Makes a call that needs a good token."""
    user = await person.get_current_user()
    return user.username


async def fail(
    client: oauth.OAuthClient,
    attempt: oauth.LoginAttempt | None,
    query: dict[str, str],
) -> errors.LoginError:
    """Ends a login that must not work."""
    with pytest.raises(errors.LoginError) as caught:
        await client.finish_login(attempt, query)
    return caught.value


def find_loud(log: pytest.LogCaptureFixture) -> list[str]:
    """Returns what an owner of a website surely sees."""
    return [
        record.getMessage()
        for record in log.records
        if record.levelno >= logging.WARNING
    ]
