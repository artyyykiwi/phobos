"""How long a person waits for Discord's limits, and who else does."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
import time

import pytest

from fake_discord import rest as fake_rest
from fake_discord import waiting
from phobos import errors
from phobos import models
from phobos import restful
from phobos.restful import people
from phobos.restful import transport
from rest import helpers


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "ada", "bob", "cleo")
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


@pytest.fixture
def patience(monkeypatch: pytest.MonkeyPatch) -> float:
    """Makes ten seconds much shorter."""
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.5)
    return 0.5


async def fail(person: restful.PersonClient) -> float:
    """Makes a call that would wait too long. Returns the seconds."""
    with pytest.raises(errors.RateLimitedError) as caught:
        await person.get_current_user()
    assert str(caught.value).startswith("GET /users/@me: 429. ")
    assert str(caught.value).endswith("Try again later.")
    return caught.value.seconds


# One person.


async def test_nobody_waits_longer_than_ten_seconds(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    assert people.LONGEST_WAIT == 10
    discord.slow_next(10.5)

    async with asyncio.timeout(2):
        assert 10 < await fail(tokens.person("ada")) <= 10.6
        # A new client for the same person remembers it.
        assert 8 < await fail(tokens.person("ada")) <= 10.6

    assert len(discord.calls) == 1


async def test_a_client_of_its_own_does_not_wait_longer_either(
    discord: fake_rest.FakeREST,
) -> None:
    discord.slow_next(10.5)

    async with (
        asyncio.timeout(2),
        restful.PersonClient("ada", url=discord.url) as person,
    ):
        assert 10 < await fail(person) <= 10.6


async def test_a_short_wait_is_no_problem(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.slow_next(0.3)

    user = await tokens.person("ada").get_current_user()

    early, late = (call.at for call in discord.calls)
    assert user.username == "ada"
    assert late - early >= 0.3


async def test_all_waits_of_one_call_count_together(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, patience: float
) -> None:
    # Each one alone is short enough.
    for _ in range(10):
        discord.slow_next(0.2)

    started = time.perf_counter()
    await fail(tokens.person("ada"))

    assert time.perf_counter() - started <= patience + 0.5
    assert 1 < len(discord.calls) <= 3


async def test_a_new_token_does_not_start_the_time_again(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, patience: float
) -> None:
    discord.slow_next(0.6 * patience)
    discord.refuse_next(401, 0, "401: Unauthorized")
    discord.slow_next(0.6 * patience)

    # For the visitor of a website, all of this is one call.
    await fail(tokens.person(helpers.Source("old", "ada")))

    assert len(discord.calls) == 3


async def test_a_call_does_not_start_after_its_time(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No limit is in the way here. Discord is only slow.
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.1)
    refused = fake_rest.RefusedError(401, 0, "401: Unauthorized")
    discord.accidents += [
        fake_rest.Accident(refused=refused, lag=0.2) for _ in range(3)
    ]

    with pytest.raises(errors.RateLimitedError, match="needed too long"):
        await tokens.person(helpers.Source("old", "ada")).request(
            "GET", "/guilds/20/channels"
        )

    assert len(discord.calls) == 1


@pytest.mark.parametrize("slow", ["get_token", "replace_token"])
async def test_a_slow_database_takes_no_time_from_the_call(
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
    patience: float,
    slow: str,
) -> None:
    source = helpers.Source("old", "ada")
    work: Callable[..., Awaitable[object]] = getattr(source, slow)

    async def work_slowly(*tokens: models.Secret) -> object:
        await asyncio.sleep(patience + 0.1)
        return await work(*tokens)

    monkeypatch.setattr(source, slow, work_slowly)

    # No limit was in the way, so the call must still go out.
    user = await tokens.person(source).get_current_user()

    assert user.username == "ada"


async def test_the_time_in_the_queue_counts_too(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, patience: float
) -> None:
    # Nobody knows a limit yet, so only one call goes ahead.
    discord.lag_next(patience + 1)
    first = asyncio.create_task(tokens.person("ada").get_current_user())
    await waiting.until(lambda: discord.calls)

    started = time.perf_counter()
    await asyncio.gather(*(fail(tokens.person("ada")) for _ in range(5)))

    assert time.perf_counter() - started >= patience - 0.05
    assert not first.done()
    assert len(discord.calls) == 1
    assert (await first).username == "ada"
    # Those who gave up have left no hole in the queue.
    await tokens.person("ada").get_current_user()


async def test_the_limit_of_a_person_outlives_their_client(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.limit("GET", "/users/@me", size=2, seconds=0.4, name="me")

    # A website makes a new client for each request.
    for _ in range(5):
        await tokens.person("ada").get_current_user()

    assert discord.too_many == 0
    assert len(discord.calls) == 5


async def test_the_limit_in_the_headers_can_be_too_long(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.limit("GET", "/users/@me", size=1, seconds=30, name="me")
    await tokens.person("ada").get_current_user()

    async with asyncio.timeout(2):
        assert 25 < await fail(tokens.person("ada")) <= 30.1

    assert len(discord.calls) == 1


@pytest.mark.parametrize("scope", ["user", "global"])
async def test_one_person_does_not_wait_for_another(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, scope: str
) -> None:
    discord.slow_next(30, scope)
    await fail(tokens.person("ada"))

    async with asyncio.timeout(2):
        await tokens.person("bob").get_current_user()
        await tokens.get_client_credentials_token(["identify"])


async def test_only_the_newest_people_are_remembered(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert people._MANY == 1_000
    monkeypatch.setattr(people, "_MANY", 2)
    for name in ("ada", "bob"):
        discord.slow_next(30)
        await fail(tokens.person(name))
    await fail(tokens.person("ada"))  # Now Bob is the oldest one.

    await tokens.person("cleo").get_current_user()
    await fail(tokens.person("ada"))

    assert len(discord.calls) == 3
    await tokens.person("bob").get_current_user()  # Discord decides.


# Everybody at this address.


async def test_a_long_block_of_the_address_stops_everybody(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Without Discord's JSON, the guard in front of Discord refused.
    discord.slow_next(36_000, body=False)
    async with asyncio.timeout(2):
        await fail(tokens.person("ada"))

        for name in ("ada", "bob"):
            assert await fail(tokens.person(name)) > 35_990
        token = models.AccessToken(
            access_token=models.Secret("a"), refresh_token=models.Secret("b")
        )
        for work in (
            tokens.exchange_code("a-code"),
            tokens.refresh_token(token),
            tokens.revoke_token(token),
        ):
            with pytest.raises(errors.RateLimitedError):
                await work

    assert len(discord.calls) == 1


async def test_a_blocked_login_stops_the_people_too(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.slow_next(36_000, body=False)

    async with asyncio.timeout(2):
        with pytest.raises(errors.RateLimitedError):
            await tokens.exchange_code("a-code")
        await fail(tokens.person("ada"))

    assert len(discord.calls) == 1


@pytest.mark.parametrize("who", ["bob", "login"])
async def test_a_short_block_of_the_address_stops_everybody_too(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    caplog: pytest.LogCaptureFixture,
    who: str,
) -> None:
    discord.slow_next(0.6, body=False)
    ada = asyncio.create_task(tokens.person("ada").get_current_user())
    await waiting.until(lambda: "too many calls" in caplog.text)

    if who == "bob":
        await tokens.person("bob").get_current_user()
    else:
        await tokens.get_client_credentials_token(["identify"])
    await ada

    refused, *others = (call.at for call in discord.calls)
    assert len(others) == 2
    assert min(others) - refused >= 0.6


async def test_a_block_also_stops_a_call_that_waited_in_its_queue(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Nobody knows a limit yet, so Ada's second call waits for the first.
    discord.lag_next(0.3)
    ada = [
        asyncio.create_task(tokens.person("ada").get_current_user())
        for _ in range(2)
    ]
    await waiting.until(lambda: discord.calls)
    discord.slow_next(0.6, body=False)

    await tokens.person("bob").get_current_user()
    await asyncio.gather(*ada)

    _, refused, *others = (call.at for call in discord.calls)
    assert len(others) == 2
    assert min(others) - refused >= 0.6


async def test_a_block_that_grows_is_waited_for_to_its_end(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # The answer to Cleo says the longest time, and it comes last.
    refused = fake_rest.too_fast(0.6, "user", body=False)
    discord.accidents.append(fake_rest.Accident(refused=refused, lag=0.2))
    discord.slow_next(0.3, body=False)
    cleo = asyncio.create_task(tokens.person("cleo").get_current_user())
    await waiting.until(lambda: discord.calls)
    ada = asyncio.create_task(tokens.person("ada").get_current_user())
    await waiting.until(lambda: "too many calls" in caplog.text)

    await tokens.person("bob").get_current_user()
    await asyncio.gather(ada, cleo)

    first, _, *others = (call.at for call in discord.calls)
    assert len(others) == 3
    assert min(others) - first >= 0.6


async def test_a_client_that_closes_while_a_call_waits_says_so(
    discord: fake_rest.FakeREST, caplog: pytest.LogCaptureFixture
) -> None:
    async with helpers.make_client(discord) as tokens:
        discord.slow_next(0.3, body=False)
        ada = asyncio.create_task(tokens.person("ada").get_current_user())
        await waiting.until(lambda: "too many calls" in caplog.text)
        bob = asyncio.create_task(tokens.person("bob").get_current_user())
        await asyncio.sleep(0)  # Bob starts, and waits for the address.

    for task in (ada, bob):
        with pytest.raises(errors.NotConnectedError, match="async with"):
            await task
    assert len(discord.calls) == 1


async def test_another_client_has_its_own_connections(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.slow_next(36_000, body=False)
    await fail(tokens.person("ada"))

    async with (
        asyncio.timeout(2),
        restful.PersonClient("bob", url=discord.url) as bob,
    ):
        await bob.get_current_user()


@pytest.mark.parametrize("body", [True, False])
async def test_a_bot_still_waits_as_long_as_discord_wants(
    discord: fake_rest.FakeREST,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    body: bool,
) -> None:
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.1)
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        discord.slow_next(0.4, body=body)
        await bot.get_current_user()
        discord.slow_next(30, body=body)
        waits = asyncio.create_task(bot.get_current_user())
        text = "Waiting 30.00 s"
        await waiting.until(lambda: text in caplog.text)
        done, _ = await asyncio.wait([waits], timeout=0.3)
        assert not done
        waits.cancel()
        await asyncio.wait([waits])

    early, late, _ = (call.at for call in discord.calls)
    assert late - early >= 0.4


# Discord has trouble.


@pytest.mark.parametrize("how", ["drop_next", "fail_next"])
async def test_reading_is_tried_again(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
    how: str,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.01, 0.01))
    go_wrong: Callable[[], None] = getattr(discord, how)
    go_wrong()

    await tokens.person("ada").get_current_user()

    assert len(discord.calls) == 2
