"""Discord refuses a call, and its answer is not the usual one."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import restful
from phobos.restful import gates
from phobos.restful import responses
from phobos.restful import routes
from phobos.restful import transport
from rest import helpers


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "ada")
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


async def test_trouble_with_a_code_is_tried_again_too(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    discord.refuse_next(503, 130000, "API resource is currently overloaded")

    await tokens.person("ada").get_current_user()

    assert len(discord.calls) == 2


async def test_a_problem_whose_name_is_no_text_is_still_an_error(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.refuse_next(400, 0, "No", error={"code": 1})

    with pytest.raises(errors.HTTPError, match=r"400\. No\."):
        await tokens.exchange_code("a-code")


async def test_a_refused_revoke_does_not_speak_of_a_bot(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.refuse_next(401, 0, "401: Unauthorized")

    with pytest.raises(errors.UnauthorizedError) as caught:
        await tokens.revoke_token(helpers.OLD)

    assert str(caught.value) == (
        "POST /oauth2/token/revoke: 401. Unauthorized. Look at the client ID "
        "and the client secret."
    )


async def test_a_dead_token_with_a_named_problem_is_still_dead(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.refuse_next(401, 0, "401: Unauthorized", error="invalid_token")

    # Only the calls for a token raise `errors.OAuthError`.
    with pytest.raises(errors.UnauthorizedError):
        await tokens.person("ada").get_current_authorization_information()


async def test_a_429_with_a_date_is_an_error_like_any_other(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # HTTP allows it, and something in front of Discord may send one.
    date = "Wed, 21 Oct 2026 07:28:00 GMT"
    discord.refuse_next(429, headers={"Retry-After": date})

    with pytest.raises(errors.HTTPError) as caught:
        await tokens.person("ada").get_current_user()

    assert caught.value.status == 429
    assert len(discord.calls) == 1


@pytest.mark.parametrize(
    ("path", "status"),
    [("/oauth2/token", 502), ("/oauth2/token", 401), ("/users/@me", 400)],
)
async def test_only_a_wrong_code_teaches_that_there_is_no_limit(
    path: str, status: int
) -> None:
    table = gates.Gates()
    route = routes.Route("POST", path)
    async with table.turn(route):
        table.learn(route, responses.Response(status=status, headers={}))

    async with table.turn(route):
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.05), table.turn(route):
                pytest.fail("Nothing is known, so only one call may go.")
