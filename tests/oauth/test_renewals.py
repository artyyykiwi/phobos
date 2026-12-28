"""What a client remembers of its renewals, and classes of your own."""

import asyncio
from collections.abc import AsyncIterator
import gc
from typing import override
import weakref

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth
from phobos.oauth import stores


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


# What followed a token.


async def test_ten_calls_at_once_save_once(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    store = await helpers.make_store(discord, client)
    person = client.person(store)

    names = await asyncio.gather(
        *(helpers.get_name(person) for _ in range(10))
    )

    assert names == ["ada"] * 10
    assert store.saves == helpers.count_refreshes(discord) == 1


async def test_a_new_token_that_is_old_by_now_is_renewed_too(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The store failed for a week, or somebody kept a very old token.
    first = await helpers.log_in(discord, client)
    second = await client.refresh_token(first)
    assert await client.refresh_token(first) == second
    monkeypatch.setattr(stores, "_EARLY", helpers.WEEK)

    third = await client.refresh_token(first)

    assert third not in (first, second)
    assert helpers.count_refreshes(discord) == 2


async def test_only_the_last_renewals_are_remembered(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stores, "_MANY", 2)
    old = [await helpers.log_in(discord, client) for _ in range(3)]
    new = [await client.refresh_token(token) for token in old]

    # Nobody may have saved the last ones yet, so they must not go.
    assert [await client.refresh_token(token) for token in old[1:]] == new[1:]
    assert helpers.count_refreshes(discord) == 3
    with pytest.raises(errors.LoginNeededError):
        await client.refresh_token(old[0])
    assert helpers.count_refreshes(discord) == 4


@pytest.mark.parametrize(
    "answer",
    [
        {"access_token": "new"},
        {"access_token": "old-access", "refresh_token": "new"},
    ],
    ids=["same-refresh", "same-access"],
)
async def test_a_token_that_is_new_by_half_is_remembered(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    answer: dict[str, str],
) -> None:
    old = models.AccessToken(
        access_token=models.Secret("old-access"),
        refresh_token=models.Secret("old-refresh"),
    )
    discord.reply_next({**answer, "expires_in": fake_oauth.WEEK})

    fresh = await client.refresh_token(old)

    assert await client.refresh_token(old) == fresh
    assert helpers.count_refreshes(discord) == 1


async def test_a_token_that_stayed_the_same_can_be_renewed_again(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    # It does not follow itself, or the search for the last one would
    # never end.
    token = await helpers.log_in(discord, client)
    assert token.refresh_token is not None
    discord.reply_next(
        {
            "access_token": token.access_token.reveal(),
            "refresh_token": token.refresh_token.reveal(),
            "expires_in": fake_oauth.WEEK,
        }
    )
    same = await client.refresh_token(token)
    assert same.access_token == token.access_token

    fresh = await client.refresh_token(token)

    assert fresh.access_token != token.access_token
    assert helpers.count_refreshes(discord) == 2


# Discord refuses.


async def test_a_remembered_refusal_says_the_same(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    token = await helpers.log_in(discord, client)
    discord.oauth.remove_app("42")
    seen: list[tuple[int, str, str]] = []
    for _ in range(2):
        with pytest.raises(errors.LoginNeededError) as caught:
            await client.refresh_token(token)
        error = caught.value
        seen.append((error.status, error.text, str(error)))

    assert helpers.count_refreshes(discord) == 1
    assert seen[0] == seen[1]
    assert seen[0][1]


async def test_a_refusal_keeps_no_request_in_memory(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stores, "_LOOK_FOR", 0.0)

    class Request:
        """What a website has in the variables of its function."""

    async def show_page(store: oauth.TokenStore) -> weakref.ref[Request]:
        request = Request()
        try:
            await client.person(store).get_current_user()
        except errors.LoginNeededError:
            return weakref.ref(request)
        raise AssertionError("This person has removed the app.")

    store = await helpers.make_store(discord, client)
    discord.oauth.remove_app("42")
    requests = [await show_page(store) for _ in range(2)]

    gc.collect()
    assert [request() for request in requests] == [None, None]
    assert helpers.count_refreshes(discord) == 1  # It is remembered.


async def test_a_token_that_nobody_can_renew_ends_the_login(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    token = await helpers.log_in(discord, client)
    store = helpers.FakeStore(models.replace(token, refresh_token=None))
    discord.oauth.remove_app("42")

    with pytest.raises(errors.LoginNeededError):
        await client.person(store).get_current_user()

    assert helpers.count_refreshes(discord) == 0


# A class of your own.


async def test_a_class_of_your_own_sees_every_renewal(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    seen: list[models.AccessToken] = []

    class Counting(oauth.OAuthClient):
        @override
        async def refresh_token(
            self, token: models.AccessToken
        ) -> models.AccessToken:
            seen.append(token)
            return await super().refresh_token(token)

    store = await helpers.make_store(discord, client)
    old = store.token
    async with Counting(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
    ) as mine:
        assert await helpers.get_name(mine.person(store)) == "ada"

    assert seen == [old]
    assert store.saves == 1


async def test_a_refusal_of_a_class_of_your_own_ends_the_call(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A call that never ends would also stop the end of the client.
    monkeypatch.setattr(stores, "_PATIENCE", 0.05)

    class Strict(oauth.OAuthClient):
        @override
        async def refresh_token(
            self, token: models.AccessToken
        ) -> models.AccessToken:
            raise errors.LoginNeededError(
                "own", status=400, code=0, text="My own rule"
            )

    store = await helpers.make_store(discord, client)
    async with Strict(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
    ) as mine:
        # Nobody knows when Discord refused, so no token can come late.
        async with asyncio.timeout(2):
            with pytest.raises(errors.LoginNeededError, match="My own rule"):
                await mine.person(store).get_current_user()

    assert store.saves == 0
