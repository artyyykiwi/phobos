"""One mistake or one stranger does not hurt all the others."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
import gc
import time
from typing import Any
import weakref

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from fake_discord import waiting
from phobos import errors
from phobos import models
from phobos import restful
from phobos.restful import people
from phobos.restful import tokens as tokens_lib
from phobos.restful import transport
from rest import helpers

TOKEN = "top-secret-access"


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "ada", "bob", TOKEN)
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


# A call that does not take the token of a person.


async def test_a_wrong_call_does_not_end_a_good_token(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    source = helpers.Source("ada", "bob")
    person = tokens.person(source)
    discord.refuse_next(401, 0, "401: Unauthorized")

    with pytest.raises(errors.UnauthorizedError) as caught:
        await person.request("GET", "/guilds/20/channels")

    assert not isinstance(caught.value, errors.LoginNeededError)
    assert str(caught.value) == (
        "GET /guilds/20/channels: 401. Unauthorized. The token of the "
        "person works. So this call does not take the token of a person."
    )
    assert not source.dead
    # The token goes on, here and in every other client.
    for one in (person, tokens.person("ada")):
        assert (await one.get_current_user()).username == "ada"


async def test_a_call_that_only_a_bot_can_make_does_not_end_a_good_token(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # A 401 for `GET /users/@me` would mean that the token is dead.
    source = helpers.Source("ada", "bob")
    person = tokens.person(source)
    discord.refuse_next(401, 0, "401: Unauthorized")

    with pytest.raises(errors.UnauthorizedError, match="does not take the"):
        await person.request("PATCH", "/users/@me", json={"username": "a"})

    assert not source.dead
    assert (await person.get_current_user()).username == "ada"


async def test_trouble_at_discord_does_not_end_a_good_token(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", ())
    source = helpers.Source("ada", "bob")
    person = tokens.person(source)
    discord.refuse_next(401, 0, "401: Unauthorized")
    discord.fail_next()  # Nobody learns if the token still works.

    with pytest.raises(errors.ServerError, match="GET /oauth2/@me"):
        await person.request("GET", "/guilds/20/channels")

    assert not source.dead
    assert (await person.get_current_user()).username == "ada"


async def test_a_dead_token_is_noticed_with_any_call(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    person = tokens.person("nobody")

    for _ in range(3):
        with pytest.raises(errors.UnauthorizedError, match="ask them to log"):
            await person.request("GET", "/guilds/20/channels")

    assert [call.path for call in discord.calls] == [
        "/guilds/20/channels",
        "/oauth2/@me",
    ]


async def test_nobody_asks_twice_when_discord_names_the_problem(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.refuse_next(401, 50025, "Invalid OAuth2 access token provided")

    with pytest.raises(errors.UnauthorizedError, match="ask them to log"):
        await tokens.person("ada").request("GET", "/guilds/20/channels")

    assert len(discord.calls) == 1


# The client secret is wrong.


async def test_a_wrong_secret_is_not_tried_again_and_again(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert tokens_lib._REST == 60
    monkeypatch.setattr(tokens_lib, "_REST", 0.2)
    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, "an-old-secret", url=discord.url
    ) as tokens:
        for _ in range(5):
            with pytest.raises(errors.OAuthError) as caught:
                await tokens.exchange_code("a-code")
            assert caught.value.error == "invalid_client"
            assert caught.value.status == 401
            assert "client secret is wrong" in str(caught.value)
        assert len(discord.calls) == 1

        # Somebody may have repaired it on Discord's page.
        await asyncio.sleep(0.25)
        with pytest.raises(errors.OAuthError):
            await tokens.exchange_code("a-code")
    assert len(discord.calls) == 2


async def test_a_wrong_code_stops_nobody(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    for _ in range(3):
        with pytest.raises(errors.OAuthError, match="invalid_grant"):
            await tokens.exchange_code("a-code")

    assert len(discord.calls) == 3
    assert await helpers.exchange(discord, tokens)


# Strangers who send wrong codes.


async def test_wrong_codes_do_not_make_everybody_wait_in_one_line(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    with pytest.raises(errors.OAuthError):
        await tokens.exchange_code("a-code")
    helpers.repeat(lambda: discord.lag_next(0.5), 5)

    tasks = [
        asyncio.create_task(tokens.exchange_code("a-code")) for _ in range(5)
    ]

    # All of them are on their way before the first one is back.
    await waiting.until(lambda: len(discord.calls) == 6)
    assert not any(task.done() for task in tasks)
    await asyncio.wait(tasks)


async def test_a_renewal_does_not_wait_for_the_logins(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    old = await helpers.exchange(discord, tokens)
    async with helpers.make_client(discord) as fresh:
        # Nobody knows a limit yet, so only one login goes ahead.
        discord.lag_next(1)
        login = asyncio.create_task(fresh.exchange_code("a-code"))
        await waiting.until(lambda: len(discord.calls) == 2)

        assert await fresh.refresh_token(old)

        assert not login.done()
        await asyncio.wait([login])


# Discord takes calls and does not answer.


async def test_a_page_does_not_wait_for_minutes(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert people.LONGEST_WAIT == people._LONGEST_READ == 10
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.3)
    monkeypatch.setattr(people, "_LONGEST_READ", 0.3)
    monkeypatch.setattr(transport, "PAUSES", (0.01,) * 50)
    helpers.repeat(lambda: discord.lag_next(1), 300)

    started = time.perf_counter()
    async with helpers.make_client(discord) as tokens:
        # More people than aiohttp has connections.
        results = await asyncio.gather(
            *(
                tokens.person(f"{number}").get_current_user()
                for number in range(150)
            ),
            return_exceptions=True,
        )

    assert {type(result) for result in results} == {errors.UnreachableError}
    assert time.perf_counter() - started < 3  # Without a limit: 6.


async def test_a_call_for_a_person_is_not_repeated_when_time_is_over(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.2)
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.5, 0.01))
    helpers.repeat(discord.fail_next, 4)

    async with helpers.make_client(discord) as tokens:
        with pytest.raises(errors.ServerError):
            await tokens.person("ada").get_current_user()

    # The second pause would end too late.
    assert len(discord.calls) == 2


# What the errors say.


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "for 1 second."),
        (0.01, "for 1 second."),
        (1, "for 1 second."),
        (1.2, "for 2 seconds."),
        (36_000, "for 36000 seconds."),
    ],
)
def test_a_limit_names_a_time_that_is_long_enough(
    seconds: float, text: str
) -> None:
    error = errors.RateLimitedError("GET /users/@me", seconds=seconds)

    assert text in str(error)
    assert error.seconds == seconds


async def test_a_full_queue_does_not_speak_for_discord(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(people, "LONGEST_WAIT", 0.1)
    discord.lag_next(0.5)
    first = asyncio.create_task(tokens.person("ada").get_current_user())
    await waiting.until(lambda: discord.calls)

    with pytest.raises(errors.RateLimitedError) as caught:
        await tokens.person("ada").get_current_user()

    assert "Too many calls wait already" in str(caught.value)
    assert "Discord wants" not in str(caught.value)
    await first


@pytest.mark.parametrize(
    "path", ["/users/@me", "/interactions/1/a-token/callback"]
)
async def test_the_log_does_not_say_that_somebody_waits_for_hours(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    caplog: pytest.LogCaptureFixture,
    path: str,
) -> None:
    discord.slow_next(36_000)

    async with asyncio.timeout(2):
        with pytest.raises(errors.RateLimitedError):
            await tokens.person("ada").request("POST", path)

    assert "too many calls. Discord wants none for 36000.00 s." in caplog.text
    assert "Waiting" not in caplog.text


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, errors.UnauthorizedError),
        (404, errors.NotFoundError),
        (500, errors.ServerError),
    ],
)
async def test_the_errors_of_a_bot_keep_their_kind(
    discord: fake_rest.FakeREST,
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    kind: type[errors.HTTPError],
) -> None:
    monkeypatch.setattr(transport, "PAUSES", ())
    discord.refuse_next(status, 0, "No", error="something")

    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        with pytest.raises(kind) as caught:
            await bot.get_current_user()

    assert type(caught.value) is kind


async def test_trouble_with_a_name_is_still_trouble(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    discord.refuse_next(503, 0, "", error="temporarily_unavailable")

    await tokens.revoke_token(helpers.OLD)  # It may be tried again.

    assert len(discord.calls) == 2


# What stays in memory, and what an error shows.


async def test_a_dead_token_keeps_no_request_in_memory(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    class Request:
        """What a website has in the variables of its function."""

    async def show_page() -> weakref.ref[Request]:
        request = Request()
        try:
            await tokens.person("nobody").get_current_user()
        except errors.UnauthorizedError:
            return weakref.ref(request)
        raise AssertionError("Nobody has this token.")

    request = await show_page()

    gc.collect()
    assert request() is None
    assert len(discord.calls) == 1


async def get_as_bot(discord: fake_rest.FakeREST) -> object:
    async with restful.RESTClient(TOKEN, url=discord.url) as bot:
        return await bot.get_current_user()


async def get_as_person(discord: fake_rest.FakeREST) -> object:
    async with restful.PersonClient(TOKEN, url=discord.url) as person:
        return await person.get_current_user()


async def get_token(discord: fake_rest.FakeREST) -> object:
    async with restful.TokenClient(1234, TOKEN, url=discord.url) as tokens:
        return await tokens.exchange_code(TOKEN, code_verifier=TOKEN)


@pytest.mark.parametrize("ask", [get_as_bot, get_as_person, get_token])
async def test_a_time_limit_of_the_program_shows_no_token(
    discord: fake_rest.FakeREST,
    ask: Callable[[fake_rest.FakeREST], Awaitable[object]],
) -> None:
    # The traceback behind it goes through aiohttp, which has the header
    # in a variable.
    discord.lag_next(1)

    with pytest.raises(TimeoutError) as caught:
        async with asyncio.timeout(0.1):
            await ask(discord)

    assert discord.calls
    shown = helpers.show(caught.value)
    assert "_send" in shown
    assert TOKEN not in shown
    header = discord.calls[0].headers["Authorization"]
    assert header.partition(" ")[2] not in shown


async def send_with_webhook(discord: fake_rest.FakeREST) -> object:
    async with restful.WebhookClient(discord.webhook_url) as hook:
        return await hook.send("x")


async def answer(discord: fake_rest.FakeREST) -> object:
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        return await bot.delete_answer(1234, models.Secret(TOKEN))


@pytest.mark.parametrize("ask", [send_with_webhook, answer, get_token])
async def test_an_answer_that_stops_in_the_middle_shows_no_token(
    discord: fake_rest.FakeREST,
    ask: Callable[[fake_rest.FakeREST], Awaitable[object]],
) -> None:
    # The answer of aiohttp has the whole address, with the token in it.
    discord.reply_next(None)
    discord.stall_next(1)

    with pytest.raises(TimeoutError) as caught:
        async with asyncio.timeout(0.2):
            await ask(discord)

    assert len(discord.calls) == 1
    shown = helpers.show(caught.value)
    assert "_send" in shown
    assert TOKEN not in shown
    assert fake_rest.WEBHOOK_TOKEN not in shown


# Mistakes that show before the first call.


def test_a_source_that_cannot_work_is_refused_at_once() -> None:
    class Source(helpers.Source):
        def replace_token(self, dead: models.Secret) -> Any:  # type: ignore[override]
            return None

    with pytest.raises(errors.SignatureError) as caught:
        restful.PersonClient(Source("ada"))

    assert "Source.replace_token must be written with async def" in str(
        caught.value
    )


def test_a_source_that_cannot_wait_for_its_token_is_refused_too() -> None:
    class Source(helpers.Source):
        def get_token(self) -> Any:
            return models.Secret("ada")

    with pytest.raises(errors.SignatureError, match=r"Source\.get_token"):
        restful.PersonClient(Source("ada"))


async def test_one_text_is_no_list_of_scopes(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    with pytest.raises(ValueError, match="The scopes are a list"):
        await tokens.get_client_credentials_token("identify")

    assert not discord.calls
