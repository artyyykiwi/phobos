"""A client for one person that a program keeps for months."""

import asyncio
from collections.abc import AsyncIterator
import gc
from typing import override
import weakref

import pytest

from fake_discord import rest as fake_rest
from fake_discord import waiting
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth
from phobos import restful
from phobos.oauth import stores

SCOPE = models.OAuth2Scope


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


# The token in the store changes.


async def test_a_new_login_with_more_scopes_counts_at_once(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = helpers.FakeStore(
        await helpers.log_in(discord, client, scopes=[SCOPE.GUILDS])
    )
    person = client.person(store)
    discord.refuse_next(403, 50026, "Missing required OAuth2 scope")
    with pytest.raises(errors.MissingScopeError):
        await person.get_current_user()

    store.token = await helpers.log_in(discord, client)
    await person.get_current_user()

    header = discord.calls[-1].headers["Authorization"]
    assert header == f"Bearer {store.token.access_token.reveal()}"


async def test_the_token_is_always_the_one_in_the_store(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = helpers.FakeStore(await helpers.log_in(discord, client))
    person = client.person(store)
    await person.get_access_token()

    # Another program renews it, and then somebody deletes it.
    store.token = await helpers.log_in(discord, client)
    assert await person.get_access_token() == store.token.access_token
    store.token = None
    with pytest.raises(errors.LoginNeededError, match="No token is stored"):
        await person.get_access_token()


async def test_a_token_that_changes_during_a_call_is_taken_at_once(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    old = await helpers.log_in(discord, client)

    class Shared(helpers.FakeStore):
        """Another program renews the token right after the first look."""

        @override
        async def load(self) -> models.AccessToken | None:
            token = await super().load()
            if self.loads == 1:
                async with helpers.make_client(discord) as other:
                    self.token = await other.refresh_token(old)
            return token

    store = Shared(old)
    assert await helpers.get_name(client.person(store)) == "ada"

    paths = [call.path for call in discord.calls[1:]]
    assert paths == ["/oauth2/token", "/users/@me", "/users/@me"]
    assert store.saves == 0


# Somebody wants to leave.


async def forget(client: oauth.OAuthClient, store: helpers.FakeStore) -> None:
    """Does what the guide shows for somebody who wants to leave."""
    assert store.token is not None
    await client.revoke_token(store.token)
    store.token = None


async def test_a_token_that_was_never_saved_ends_too(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = await helpers.make_store(discord, client)
    store.problems = [OSError("The disk is full")]
    with pytest.raises(OSError, match="full"):
        await client.person(store).get_current_user()

    await forget(client, store)

    assert not discord.oauth.permits


async def test_a_token_that_is_renewed_just_now_ends_too(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = await helpers.make_store(discord, client)
    discord.lag_next(0.1, after=True)
    task = asyncio.create_task(helpers.get_name(client.person(store)))
    await waiting.until(lambda: helpers.count_refreshes(discord) == 1)

    await forget(client, store)
    await asyncio.wait([task])

    assert not discord.oauth.permits


async def test_a_token_that_nobody_could_renew_can_still_end(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = await helpers.make_store(discord, client)
    discord.lag_next(0.1)
    discord.accidents[0].refused = fake_rest.RefusedError(502, 0, "")
    task = asyncio.create_task(helpers.get_name(client.person(store)))
    await waiting.until(lambda: helpers.count_refreshes(discord) == 1)

    await forget(client, store)
    await asyncio.wait([task])

    assert isinstance(task.exception(), errors.ServerError)
    assert not discord.oauth.permits


# What stays in memory.


class Request:
    """What a website has in the variables of its function."""


async def show_page(person: restful.PersonClient) -> weakref.ref[Request]:
    """Answers one request, and it does not work."""
    request = Request()
    try:
        await person.get_current_user()
    except (OSError, errors.LoginNeededError):
        return weakref.ref(request)
    raise AssertionError("This call cannot work.")


async def test_a_renewal_that_failed_keeps_no_request(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stores, "_LOOK_FOR", 0.0)
    store = await helpers.make_store(discord, client)
    person = client.person(store)
    store.problems = [OSError("The disk is full")]
    unsaved = await show_page(person)
    gc.collect()
    assert unsaved() is None

    store.token = (await helpers.make_store(discord, client)).token
    discord.oauth.remove_app("42")
    refused = await show_page(person)
    gc.collect()
    assert refused() is None
