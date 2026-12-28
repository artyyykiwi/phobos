"""What people write into their own store."""

import asyncio
from collections.abc import AsyncIterator
import datetime
import functools
import types
from typing import Any, override

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth
from phobos import restful


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def client(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[oauth.OAuthClient]:
    async with helpers.make_client(discord) as opened:
        yield opened


@pytest.fixture
async def token(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> models.AccessToken:
    """Belongs to somebody who logged in almost a week ago."""
    fresh = await helpers.log_in(discord, client)
    return helpers.leave(fresh, datetime.timedelta(seconds=30))


class CuriousStore(helpers.FakeStore):
    """Makes a call for the person while it saves their token."""

    def __init__(
        self, client: oauth.OAuthClient, token: models.AccessToken
    ) -> None:
        super().__init__(token)
        self.client = client
        self.person = client.person(self)
        self.names: list[str] = []

    @override
    async def save(self, token: models.AccessToken) -> None:
        self.names.append(await helpers.get_name(self.person))
        self.names.append(await helpers.get_name(self.client.person(token)))
        await super().save(token)
        self.names.append(await helpers.get_name(self.client.person(self)))


@pytest.mark.parametrize("stored", [{"access_token": "a"}, "secret", b"{}"])
async def test_a_store_that_returns_something_else(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient, stored: Any
) -> None:
    person = client.person(helpers.FakeStore(stored))

    with pytest.raises(ValueError, match=r"models\.decode\(") as caught:
        await person.get_current_user()

    kind = type(stored).__name__
    assert f"`load` returned a {kind}" in str(caught.value)
    assert "secret" not in str(caught.value)
    assert not discord.calls


async def test_save_can_make_calls_for_the_person(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    token: models.AccessToken,
) -> None:
    curious = CuriousStore(client, token)

    async with asyncio.timeout(5):
        assert await helpers.get_name(curious.person) == "ada"

    assert curious.names == ["ada"] * 3
    assert curious.saves == 1
    assert helpers.count_refreshes(discord) == 1


class RashStore(helpers.FakeStore):
    """Asks for the person before it has stored anything."""

    def __init__(
        self, client: oauth.OAuthClient, token: models.AccessToken
    ) -> None:
        super().__init__(token)
        self.client = client

    @override
    async def save(self, token: models.AccessToken) -> None:
        assert self.saves < 10, "Each save starts the next one."
        self.saves += 1
        await self.client.person(self).get_current_user()
        self.token = token


async def test_save_can_ask_for_the_person_with_the_store_itself(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    token: models.AccessToken,
) -> None:
    rash = RashStore(client, token)

    assert await helpers.get_name(client.person(rash)) == "ada"

    assert helpers.count_refreshes(discord) == 1


class SocialStore(helpers.FakeStore):
    """Makes a call for a friend while it saves the token of a person."""

    def __init__(
        self, friend: restful.PersonClient, token: models.AccessToken
    ) -> None:
        super().__init__(token)
        self.friend = friend
        self.names: list[str] = []

    @override
    async def save(self, token: models.AccessToken) -> None:
        self.names.append(await helpers.get_name(self.friend))
        await super().save(token)


async def test_save_can_make_calls_for_somebody_else(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    token: models.AccessToken,
) -> None:
    attempt = client.start_login()
    bob = fake_oauth.ada() | {"id": "43", "username": "bob"}
    query = discord.oauth.press(attempt.url, user=bob)
    fresh = await client.finish_login(attempt, query)
    # Both tokens end soon, so one renewal runs inside the other.
    theirs = helpers.FakeStore(
        helpers.leave(fresh, datetime.timedelta(seconds=30))
    )
    social = SocialStore(client.person(theirs), token)

    async with asyncio.timeout(5):
        assert await helpers.get_name(client.person(social)) == "ada"

    assert social.names == ["bob"]
    assert theirs.saves == social.saves == 1
    assert helpers.count_refreshes(discord) == 2


def load_at_once(self: object) -> None:
    raise AssertionError("Nobody may call this.")


def save_at_once(self: object, token: object) -> None:
    raise AssertionError("Nobody may call this.")


async def load(self: object) -> None:
    raise AssertionError("Nobody may call this.")


async def save(self: object, token: object) -> None:
    raise AssertionError("Nobody may call this.")


WRONG: list[tuple[dict[str, object], str]] = [
    ({"load": load_at_once, "save": save}, "load_at_once must .* async def"),
    ({"load": load, "save": save_at_once}, "save_at_once must .* async def"),
    ({"load": save, "save": save}, "save cannot .* asks for 'token'"),
    ({"load": load, "save": load}, "load cannot .* too few values"),
]


@pytest.mark.parametrize(("methods", "problem"), WRONG)
def test_a_store_that_cannot_work_is_refused_at_once(
    methods: dict[str, object], problem: str
) -> None:
    client = oauth.OAuthClient(1234, "secret")
    kind: Any = type("Store", (), methods)

    with pytest.raises(errors.SignatureError, match=problem):
        client.person(kind())
    with pytest.raises(errors.SignatureError):
        client.person(kind)


def test_a_store_needs_both_methods() -> None:
    client = oauth.OAuthClient(1234, "secret")
    store: Any = type("Store", (), {"load": load})()

    with pytest.raises(ValueError, match="needs all methods"):
        client.person(store)


async def test_a_store_can_have_methods_from_functools(
    client: oauth.OAuthClient, token: models.AccessToken
) -> None:
    # One function for every table is a common way to write a store.
    table = helpers.FakeStore(token)
    store: Any = types.SimpleNamespace(
        load=functools.partial(helpers.FakeStore.load, table),
        save=functools.partial(helpers.FakeStore.save, table),
    )

    assert await helpers.get_name(client.person(store)) == "ada"
    assert table.saves == 1

    store.save = functools.partial(save_at_once, table)
    with pytest.raises(errors.SignatureError, match="with async def"):
        client.person(store)
