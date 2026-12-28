"""What Discord must not get twice, and what nobody must see."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
import logging

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from fake_discord import waiting
from phobos import errors
from phobos import models
from phobos import restful
from phobos.restful import people
from phobos.restful import transport
from rest import helpers

type Work = Callable[[restful.TokenClient], Awaitable[object]]

SPEND: dict[str, Work] = {
    "exchange": lambda tokens: tokens.exchange_code("a-code"),
    "refresh": lambda tokens: tokens.refresh_token(helpers.OLD),
    "credentials": lambda tokens: tokens.get_client_credentials_token(
        [models.OAuth2Scope.IDENTIFY]
    ),
}
"""The calls that Discord must not get twice."""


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


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shortens the pauses between tries, but keeps their number."""
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.01, 0.01))


# Trying again.


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("how", ["drop", "fail"])
@pytest.mark.parametrize("name", list(SPEND))
async def test_what_works_only_once_is_never_sent_twice(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    name: str,
    how: str,
    after: bool,
) -> None:
    if how == "drop":
        discord.drop_next(after=after)
    else:
        discord.fail_next(after=after)

    with pytest.raises((errors.UnreachableError, errors.ServerError)):
        await SPEND[name](tokens)

    assert len(discord.calls) == 1


@pytest.mark.usefixtures("quick")
async def test_a_code_is_not_sent_again_when_discord_is_slow(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transport, "LONGEST_READ", 0.05)
    discord.lag_next(0.3, after=True)

    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
    ) as tokens:
        with pytest.raises(errors.UnreachableError):
            await helpers.exchange(discord, tokens)

    assert len(discord.calls) == 1


async def test_a_code_that_reached_nobody_is_sent_again(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.1,) * 50)
    await discord.go_away()
    login = asyncio.create_task(helpers.exchange(discord, tokens))
    await waiting.until(lambda: "Trying again" in caplog.text)
    await discord.come_back()

    assert (await login).refresh_token is not None
    assert len(discord.calls) == 1


async def test_a_code_that_came_too_early_is_sent_again(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Discord has not looked at it when it says 429.
    discord.slow_next(0.1)

    await helpers.exchange(discord, tokens)

    early, late = (call.at for call in discord.calls)
    assert late - early >= 0.1


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("how", ["drop", "fail"])
async def test_revoke_may_be_sent_twice(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, how: str
) -> None:
    token = await helpers.exchange(discord, tokens)
    if how == "drop":
        discord.drop_next(after=True)
    else:
        discord.fail_next(after=True)

    await tokens.revoke_token(token)

    paths = [call.path for call in discord.calls[1:]]
    assert paths == ["/oauth2/token/revoke"] * 2


async def test_nobody_waits_hours_for_a_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Addresses that many programs share got such answers.
    discord.slow_next(36_000, body=False)

    for _ in range(3):
        async with asyncio.timeout(2):
            with pytest.raises(errors.RateLimitedError) as caught:
                await tokens.exchange_code("a-code")
        assert 35_990 < caught.value.seconds <= 36_001
        assert caught.value.status == 429

    assert people.LONGEST_WAIT == 10
    assert len(discord.calls) == 1


async def test_a_redirect_gets_no_secret(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    refused = fake_rest.RefusedError(
        307, 0, "", headers={"Location": f"{discord.url}/users/@me"}
    )
    discord.accidents.append(fake_rest.Accident(refused=refused))

    with pytest.raises(errors.HTTPError):
        await tokens.exchange_code("a-code")

    assert len(discord.calls) == 1


# Open and closed, and what stays hidden.


async def test_the_client_works_only_inside_its_block(
    discord: fake_rest.FakeREST,
) -> None:
    tokens = restful.TokenClient(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
    )

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await helpers.exchange(discord, tokens)
    for _ in range(2):  # A closed one can be opened again.
        async with tokens:
            await helpers.exchange(discord, tokens)
            with pytest.raises(errors.AlreadyUsedError):
                await tokens.__aenter__()
    with pytest.raises(errors.NotConnectedError, match="async with"):
        await helpers.exchange(discord, tokens)


async def test_a_client_from_another_event_loop_says_so(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    async def log_in() -> None:
        await tokens.exchange_code("a-code")

    with pytest.raises(errors.NotConnectedError, match="another event loop"):
        await asyncio.to_thread(asyncio.run, log_in())

    assert discord.calls == []


async def test_a_call_from_another_event_loop_stops_nobody(
    discord: fake_rest.FakeREST,
) -> None:
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        discord.lag_next(0.2)
        # Nobody knows the limit yet, so the second one waits.
        tasks = [
            asyncio.create_task(bot.send_message(10, "x")) for _ in range(2)
        ]
        await waiting.until(lambda: discord.calls)

        async def ask() -> None:
            async with asyncio.timeout(1):
                await bot.get_current_user()

        with pytest.raises(errors.NotConnectedError, match="another event"):
            await asyncio.to_thread(asyncio.run, ask())

        _, pending = await asyncio.wait(tasks, timeout=3)
        for task in pending:
            task.cancel()
    assert not pending
    assert len(discord.calls) == 2


@pytest.mark.usefixtures("quick")
async def test_nothing_secret_is_ever_shown(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    code = helpers.get_code(discord, pkce=True)
    token = await tokens.exchange_code(
        code, redirect_uri=fake_oauth.REDIRECT, code_verifier=helpers.VERIFIER
    )
    basic = discord.calls[0].headers["Authorization"].split()[1]
    shown = [repr(token), str(token), repr(tokens), repr(vars(tokens))]
    calls: list[Work] = [
        lambda tokens: tokens.exchange_code(
            code, code_verifier=helpers.VERIFIER
        ),
        lambda tokens: tokens.refresh_token(token),
        lambda tokens: tokens.revoke_token(token),
    ]
    accidents: list[Callable[[], None]] = [
        lambda: discord.refuse_next(400, 50035, "Invalid Form Body"),
        lambda: discord.slow_next(60),
        lambda: helpers.repeat(discord.drop_next, 4),
        lambda: helpers.repeat(discord.garble_next, 4),
        lambda: discord.reply_next(b"no JSON"),
    ]

    for call in calls:
        for accident in accidents:
            accident()
            # A new client, because one remembers its limits.
            async with restful.TokenClient(
                fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
            ) as fresh:
                try:
                    await call(fresh)
                except errors.PhobosError as error:
                    shown.append(helpers.show(error))
            discord.accidents.clear()
    await tokens.refresh_token(token)
    with pytest.raises(errors.LoginNeededError) as caught:
        await tokens.refresh_token(token)
    shown.append(helpers.show(caught.value))

    assert len(shown) == 4 + 14 + 1  # `revoke_token` reads no answer.
    assert "POST /oauth2/token" in caplog.text
    shown.append(caplog.text)
    for secret in (
        fake_oauth.SECRET,
        basic,
        code,
        helpers.VERIFIER,
        token.access_token.reveal(),
        helpers.reveal(token.refresh_token),
    ):
        assert not [text for text in shown if secret in text]


async def test_an_unreadable_answer_leaves_no_token_in_a_variable(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    broken: dict[str, object] = {"access_token": "hidden", "expires_in": []}
    for spend in SPEND.values():
        discord.reply_next(broken)
        with pytest.raises(errors.DecodeError, match="expires_in") as caught:
            await spend(tokens)
        assert "hidden" not in helpers.show(caught.value)


async def test_a_cookie_of_one_visitor_does_not_reach_the_next(
    discord: fake_rest.FakeREST,
) -> None:
    refused = fake_rest.RefusedError(
        400, 0, "", headers={"Set-Cookie": "visitor=ada"}
    )
    discord.accidents.append(fake_rest.Accident(refused=refused))
    # An address without a name would get no cookie from anybody.
    url = discord.url.replace("127.0.0.1", "localhost")

    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=url
    ) as tokens:
        with pytest.raises(errors.HTTPError):
            await tokens.exchange_code("a-code")
        await helpers.exchange(discord, tokens)

    assert "Cookie" not in discord.calls[1].headers
