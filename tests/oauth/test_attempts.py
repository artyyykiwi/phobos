"""Somebody comes back from Discord with an address that is wrong."""

from collections.abc import AsyncIterator, Iterator
import datetime
import json
import logging
from typing import Any
import urllib.parse

import pytest

from fake_discord import rest as fake_rest
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth

SCOPE = models.OAuth2Scope
START_AGAIN = "Please start again"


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
def log(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    """Keeps every line of Phobos, also the quiet ones."""
    with caplog.at_level(logging.DEBUG, logger="phobos"):
        yield caplog


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "x" * 43},
        {"state": ""},
        {"state": "é"},
        {"state": "\ud800"},
        {"state": None},
        # An error is no way around the check.
        {"state": None, "error": "access_denied", "code": None},
        {"state": "x", "error": "access_denied", "code": None},
    ],
)
async def test_a_login_of_somebody_else_never_reaches_discord(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    changes: dict[str, str | None],
) -> None:
    attempt = client.start_login()
    changed = discord.oauth.press(attempt.url) | changes
    query = {name: text for name, text in changed.items() if text is not None}

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginError
    assert START_AGAIN in str(error)
    assert not discord.calls


async def test_the_state_of_another_login_does_not_fit(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    theirs, mine = client.start_login(), client.start_login()
    query = discord.oauth.press(theirs.url)

    assert START_AGAIN in str(await helpers.fail(client, mine, query))
    # They logged out in between, or their session has ended.
    assert START_AGAIN in str(await helpers.fail(client, None, query))
    assert not discord.calls


async def test_a_stolen_code_does_not_fit_into_another_login(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    theirs, mine = client.start_login(), client.start_login()
    stolen = discord.oauth.press(theirs.url)
    query = discord.oauth.press(mine.url) | {"code": stolen["code"]}

    error = await helpers.fail(client, mine, query)

    assert type(error) is errors.LoginError
    assert not discord.oauth.permits


async def test_a_login_ends_after_ten_minutes(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    minute = datetime.timedelta(minutes=1)
    late = models.replace(attempt, started_at=attempt.started_at - 10 * minute)
    slow = models.replace(attempt, started_at=attempt.started_at - 9 * minute)

    assert "10 minutes" in str(await helpers.fail(client, late, query))
    assert not discord.calls
    assert await client.finish_login(slow, query)


async def test_an_answer_of_another_website_is_refused(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    cancelled = discord.oauth.press(attempt.url, cancel=True)
    finished = discord.oauth.press(attempt.url)
    for name in ("https://evil.example", "https://discord.com/", ""):
        for query in (cancelled, finished):
            error = await helpers.fail(client, attempt, query | {"iss": name})
            assert type(error) is errors.LoginError
            assert "evil" not in str(error)

    assert not discord.calls
    assert "'https://evil.example'" in helpers.find_loud(log)[0]


async def test_the_code_alone_is_only_for_who_comes_back(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    # For programs that exchange the code themselves.
    theirs, mine = client.start_login(), client.start_login()
    query = discord.oauth.press(mine.url)
    late = models.replace(mine, started_at=mine.started_at - helpers.WEEK)

    with pytest.raises(errors.LoginError, match=START_AGAIN):
        mine.read_code(discord.oauth.press(theirs.url))
    with pytest.raises(errors.LoginError, match=START_AGAIN):
        late.read_code(query)
    with pytest.raises(errors.LoginError, match="did not accept"):
        mine.read_code(query | {"iss": "https://evil.example"})
    with pytest.raises(errors.LoginCancelledError):
        mine.read_code(discord.oauth.press(mine.url, cancel=True))

    assert await client.exchange_code(
        mine.read_code(query),
        redirect_uri=mine.redirect_uri,
        code_verifier=mine.code_verifier,
    )


async def test_somebody_presses_cancel(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url, cancel=True)

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginCancelledError
    assert "did not allow" in str(error)
    assert not discord.calls
    # That is nothing for the owner of the website.
    assert not helpers.find_loud(log)


async def test_a_refusal_of_discord_is_in_the_log(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    code = query.pop("code")
    query |= {"error": "invalid_scope", "error_description": "It is unknown"}

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginError
    assert "invalid_scope" not in str(error)
    [line] = helpers.find_loud(log)
    assert "'invalid_scope'" in line
    assert "'It is unknown'" in line

    # Everybody can write this address, so it must not wake anybody up.
    assert not [one for one in log.records if one.levelno >= logging.ERROR]
    # An error counts, also when a code stands beside it.
    await helpers.fail(client, attempt, query | {"code": code})
    assert not discord.calls


async def test_an_address_without_a_code_is_refused(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)

    for text in ("", None):
        changed = {name: query[name] for name in ("state", "iss")}
        if text is not None:
            changed["code"] = text
        assert (
            type(await helpers.fail(client, attempt, changed))
            is errors.LoginError
        )
    assert not discord.calls


@pytest.mark.parametrize("code", ["\udcff", "é", "a\nb", "a" * 501], ids=ascii)
async def test_a_code_that_cannot_be_one_never_reaches_discord(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient, code: str
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url) | {"code": code}

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginError
    assert not discord.calls


async def test_text_from_the_address_cannot_play_tricks_in_the_log(
    client: oauth.OAuthClient, log: pytest.LogCaptureFixture
) -> None:
    attempt = client.start_login()
    trick = "x\n2026-12-28 ERROR \x1b[31m\u202e" + 5_000 * "y"
    state = {"state": attempt.state.reveal()}

    await helpers.fail(client, attempt, state | {"iss": trick})
    await helpers.fail(
        client, attempt, state | {"error": trick, "error_description": trick}
    )

    first, second = helpers.find_loud(log)
    for line in (first, second):
        assert line.isprintable()
        assert "x\\n2026" in line
    assert len(first) < 200
    assert len(second) < 400


@pytest.mark.parametrize(
    "query",
    [
        "state=a&code=secret-code",
        urllib.parse.parse_qs("state=a&code=secret-code"),
        None,
    ],
)
async def test_an_address_that_nobody_has_read_yet(
    client: oauth.OAuthClient, query: Any
) -> None:
    with pytest.raises(ValueError, match="parse_qsl") as caught:
        await client.finish_login(client.start_login(), query)

    assert "secret-code" not in str(caught.value)


async def test_an_attempt_survives_as_json(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    for scopes in ([SCOPE.IDENTIFY], [SCOPE.ROLE_CONNECTIONS_WRITE]):
        attempt = client.start_login(scopes=scopes)

        raw = models.encode(attempt)
        read = models.decode(raw, oauth.LoginAttempt)

        assert isinstance(json.loads(raw), dict)
        assert read == attempt
        query = discord.oauth.press(read.url)
        assert (await client.finish_login(read, query)).scopes == (*scopes,)


def test_the_package_rich_shows_no_state_either(
    client: oauth.OAuthClient,
) -> None:
    # Many people use `rich` for their tracebacks, and it does not ask
    # for `repr`. The state is in the address of the page too.
    attempt = client.start_login()

    assert attempt.state.reveal() not in str(list(attempt.__rich_repr__()))


async def test_an_answer_without_a_name_of_discord_is_fine(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    del query["iss"]

    assert await client.finish_login(attempt, query)
