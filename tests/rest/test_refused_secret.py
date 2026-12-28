"""Discord refuses the client secret, and Phobos stops asking."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import restful
from phobos.restful import tokens as tokens_lib
from rest import helpers

WORKS: dict[str, Callable[[restful.TokenClient], Awaitable[object]]] = {
    "exchange": lambda tokens: tokens.exchange_code("a-code"),
    "refresh": lambda tokens: tokens.refresh_token(helpers.OLD),
    "revoke": lambda tokens: tokens.revoke_token(helpers.OLD),
}


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


@pytest.mark.parametrize("name", list(WORKS))
async def test_a_wrong_secret_stops_every_kind_of_call(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, name: str
) -> None:
    discord.refuse_next(401, error="invalid_client")

    for work in (WORKS[name], *WORKS.values()):
        with pytest.raises(errors.OAuthError, match="client secret is wrong"):
            await work(tokens)

    assert len(discord.calls) == 1


async def test_calls_that_wait_already_do_not_go_out_either(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    refused = fake_rest.RefusedError(401, 0, "", error="invalid_client")
    discord.accidents.append(fake_rest.Accident(refused=refused, lag=0.1))

    results = await asyncio.gather(
        *(tokens.exchange_code("a-code") for _ in range(10)),
        return_exceptions=True,
    )

    assert [type(error) for error in results] == [errors.OAuthError] * 10
    assert len(discord.calls) == 1


async def test_many_visitors_do_not_make_the_rest_longer(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tokens_lib, "_REST", 0.1)
    discord.refuse_next(401, error="invalid_client")

    # Somebody repairs the secret, and the visitors never stop.
    async with asyncio.timeout(5):
        while len(discord.calls) < 2:
            with pytest.raises(errors.OAuthError):
                await tokens.exchange_code("a-code")
            await asyncio.sleep(0.01)

    assert await helpers.exchange(discord, tokens)


async def test_only_discord_says_that_the_secret_is_wrong(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.refuse_next(401, 0, "401: Unauthorized")

    with pytest.raises(errors.HTTPError) as caught:
        await tokens.revoke_token(helpers.OLD)

    assert "invalid_client" not in str(caught.value)
    # Something else was wrong, and nobody else has to wait for it.
    assert await helpers.exchange(discord, tokens)
