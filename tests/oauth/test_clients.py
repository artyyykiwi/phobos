"""A login from the first link to the token."""

from collections.abc import AsyncIterator, Iterator
import datetime
import logging
import traceback

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import helpers
from oauth import websites
from phobos import errors
from phobos import models
from phobos import oauth
from phobos import permissions
from phobos.restful import transport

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


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shortens the pauses between tries, but keeps their number."""
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.01, 0.01))


@pytest.fixture
def log(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    """Keeps every line of Phobos, also the quiet ones."""
    with caplog.at_level(logging.DEBUG, logger="phobos"):
        yield caplog


# A login that works.


async def test_a_whole_login(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    before = datetime.datetime.now(datetime.UTC)
    token = await client.finish_login(attempt, query)

    assert discord.oauth.pages[0]["scope"] == "identify"
    assert discord.oauth.pages[0]["prompt"] == "none"
    assert token.scopes == (SCOPE.IDENTIFY,)
    assert token.expires_at is not None
    lifetime = token.expires_at - before
    # A token must never seem to last longer than it does.
    assert abs(lifetime - helpers.WEEK) < datetime.timedelta(seconds=5)
    assert await helpers.get_name(client.person(token)) == "ada"


async def test_every_login_has_new_secrets(client: oauth.OAuthClient) -> None:
    attempts = [client.start_login() for _ in range(20)]
    secrets = {one.state for one in attempts}
    secrets |= {one.code_verifier for one in attempts if one.code_verifier}

    assert len(secrets) == 40
    # 32 random bytes, and Discord wants at least so many characters.
    texts = [one.reveal() for one in secrets]
    assert {len(text) for text in texts} == {43}
    assert all(len({*signs}) > 1 for signs in zip(*texts, strict=True))


def test_a_start_needs_no_connection_and_shows_no_verifier() -> None:
    client = oauth.OAuthClient(
        1234, "secret", redirect_uri="https://a.example"
    )

    attempt = client.start_login()

    assert attempt.code_verifier is not None
    assert attempt.state.reveal() in attempt.url
    assert attempt.code_verifier.reveal() not in attempt.url


async def test_one_login_can_ask_for_something_else(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    discord.oauth.guild = {"id": "99", "name": "Home"}
    attempt = client.start_login(
        scopes=[SCOPE.BOT, SCOPE.IDENTIFY],
        prompt="consent",
        permissions=permissions.Permissions.SEND_MESSAGES,
        guild_id=99,
        redirect_uri="http://localhost:8080/callback",
    )
    token = await client.finish_login(
        attempt, discord.oauth.press(attempt.url)
    )

    page = discord.oauth.pages[0]
    assert page["scope"] == "bot identify"
    assert page["prompt"] == "consent"
    assert page["permissions"] == "2048"
    assert page["guild_id"] == "99"
    assert page["redirect_uri"] == "http://localhost:8080/callback"
    assert token.guild is not None
    assert token.guild.id == 99


async def test_somebody_who_only_adds_the_bot_comes_back_too(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    # Without `response_type`, Discord adds the bot and stays there.
    discord.oauth.guild = {"id": "99", "name": "Home"}
    attempt = client.start_login(scopes=[SCOPE.BOT])

    assert "response_type=code" in attempt.url
    token = await client.finish_login(
        attempt, discord.oauth.press(attempt.url)
    )

    assert token.scopes == ()
    assert token.guild is not None
    assert token.guild.id == 99


async def test_linked_roles_work_without_a_code_verifier(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    attempt = client.start_login(
        scopes=[SCOPE.IDENTIFY, SCOPE.ROLE_CONNECTIONS_WRITE]
    )

    assert attempt.code_verifier is None
    token = await client.finish_login(
        attempt, discord.oauth.press(attempt.url)
    )

    assert SCOPE.ROLE_CONNECTIONS_WRITE in token.scopes
    form = helpers.find_forms(discord, "authorization_code")[0]
    assert "code_verifier" not in form


async def test_a_public_client_works_without_a_secret(
    discord: fake_rest.FakeREST,
) -> None:
    discord.oauth.is_public = True
    async with oauth.OAuthClient(
        fake_oauth.CLIENT_ID,
        redirect_uri=fake_oauth.REDIRECT,
        is_public=True,
        url=discord.url,
    ) as client:
        token = await helpers.log_in(discord, client)
        fresh = await client.refresh_token(token)

        assert await helpers.get_name(client.person(fresh)) == "ada"
        with pytest.raises(ValueError, match="public client cannot ask"):
            client.start_login(scopes=[SCOPE.ROLE_CONNECTIONS_WRITE])

    for call in discord.calls[:2]:
        assert call.fields["client_id"] == str(fake_oauth.CLIENT_ID)
        assert "Authorization" not in call.headers


def test_a_login_needs_a_way_back_and_a_scope() -> None:
    with pytest.raises(ValueError, match="needs a `redirect_uri`"):
        oauth.OAuthClient(1234, "secret").start_login()

    client = oauth.OAuthClient(
        1234, "secret", redirect_uri="https://a.example", scopes=[]
    )
    with pytest.raises(ValueError, match="needs a scope"):
        client.start_login()


def test_an_empty_setting_of_one_login_is_noticed() -> None:
    # It is there but empty, so the client must not use its own.
    client = oauth.OAuthClient(
        1234, "secret", redirect_uri="https://a.example"
    )

    with pytest.raises(ValueError, match="redirect URI"):
        client.start_login(redirect_uri="")
    with pytest.raises(ValueError, match="needs a scope"):
        client.start_login(scopes=[])


@pytest.mark.parametrize("place", [0, 1])
def test_a_secret_that_somebody_could_guess_is_refused(place: int) -> None:
    client = oauth.OAuthClient(
        1234, "secret", redirect_uri="https://a.example"
    )
    good = [models.Secret(f"{number}" * 43) for number in "12"]
    assert client.prepare_login(*good).state == good[0]

    good[place] = models.Secret("2" * 42)

    with pytest.raises(ValueError, match="need 43 characters") as caught:
        client.prepare_login(*good)
    assert "222" not in str(caught.value)


async def test_a_client_that_is_not_open_is_a_mistake_of_the_program(
    discord: fake_rest.FakeREST,
) -> None:
    client = helpers.make_client(discord)
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await client.finish_login(attempt, query)


# Discord does not give a token.


async def test_a_code_works_once(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    await client.finish_login(attempt, query)

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginError
    assert "used before" in str(error)
    # Everybody can cause this with an old address.
    assert not helpers.find_loud(log)


async def test_one_login_that_is_wrong_wakes_nobody_up(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    # Everybody can change the link to Discord in their own browser.
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    discord.refuse_next(400, error="invalid_request")

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginError
    assert "Nobody can log in" not in log.text
    [line] = helpers.find_loud(log)
    assert "invalid_request" in line
    assert not [one for one in log.records if one.levelno >= logging.ERROR]


@pytest.mark.usefixtures("quick")
async def test_nobody_can_log_in_while_discord_is_down(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    await discord.go_away()

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginUnavailableError
    assert isinstance(error.__cause__, errors.UnreachableError)
    assert "try again later" in str(error)
    assert "Nobody can log in now" in helpers.find_loud(log)[-1]

    # The code has never arrived, so it is still good.
    await discord.come_back()
    assert await client.finish_login(attempt, query)


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("way", ["error", "lost", "garbage"])
async def test_a_code_that_may_have_arrived_is_not_sent_again(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient, way: str
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    if way == "error":
        discord.fail_next(500)
    elif way == "lost":
        discord.drop_next(after=True)
    else:
        discord.reply_next({"token_type": "Bearer", "expires_in": 5})

    error = await helpers.fail(client, attempt, query)

    cause = {
        "error": errors.ServerError,
        "lost": errors.UnreachableError,
        "garbage": errors.DecodeError,
    }
    assert type(error) is errors.LoginUnavailableError
    assert type(error.__cause__) is cause[way]
    assert len(discord.calls) == 1


@pytest.mark.parametrize("is_for_the_address", [False, True])
async def test_no_visitor_waits_for_a_long_limit(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    is_for_the_address: bool,
) -> None:
    # The server ends the test long before the limit is over.
    discord.slow_next(36_000, body=not is_for_the_address)

    for _ in range(3):
        attempt = client.start_login()
        query = discord.oauth.press(attempt.url)
        error = await helpers.fail(client, attempt, query)

        assert type(error) is errors.LoginUnavailableError
        assert isinstance(error.__cause__, errors.RateLimitedError)
        assert 35_990 < error.__cause__.seconds <= 36_000
    assert len(discord.calls) == 1


async def test_a_limit_for_one_person_wakes_nobody_up(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    website = oauth.WebLogin(client, key="k" * 43)
    visitor = websites.Browser()
    query = discord.oauth.press(visitor.open(website))
    discord.accidents.append(fake_rest.Accident())
    discord.slow_next(20)  # Only for the question who this is.

    with pytest.raises(errors.LoginUnavailableError, match="try again later"):
        await website.finish(visitor.header, query)

    assert helpers.find_loud(caplog)
    assert {record.levelname for record in caplog.records} == {"WARNING"}


async def test_a_short_limit_is_no_problem(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    discord.slow_next(0.05)

    assert await helpers.log_in(discord, client)
    assert len(discord.calls) == 2


async def test_a_wrong_client_secret_is_one_clear_line_in_the_log(
    discord: fake_rest.FakeREST, log: pytest.LogCaptureFixture
) -> None:
    async with oauth.OAuthClient(
        fake_oauth.CLIENT_ID,
        "wrong-secret",
        redirect_uri=fake_oauth.REDIRECT,
        url=discord.url,
    ) as client:
        attempt = client.start_login()
        query = discord.oauth.press(attempt.url)
        error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginUnavailableError
    assert "secret" not in str(error)
    assert isinstance(error.__cause__, errors.OAuthError)
    assert error.__cause__.error == "invalid_client"
    [line] = helpers.find_loud(log)
    assert "client secret is wrong" in line
    assert "https://discord.com/developers/applications" in line
    assert "\n" not in line


async def test_an_app_that_may_not_log_in_wakes_the_owner_up(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    attempt = client.start_login()
    query = discord.oauth.press(attempt.url)
    discord.refuse_next(400, error="unauthorized_client")

    error = await helpers.fail(client, attempt, query)

    assert type(error) is errors.LoginUnavailableError
    # Many alarms wait for this level.
    [record] = [one for one in log.records if one.levelno >= logging.ERROR]
    assert "Nobody can log in now" in record.getMessage()


# Nothing secret gets out.


def read_shown(error: BaseException) -> str:
    """Collects what tools print about an error."""
    shown = traceback.format_exception(error)
    at: BaseException | None = error
    while at is not None:
        frame = at.__traceback__
        while frame is not None:
            names = frame.tb_frame.f_locals
            if "phobos" in frame.tb_frame.f_globals["__name__"]:
                # It came from outside, so everybody can see it there.
                shown += [
                    repr(names[name]) for name in names if name != "query"
                ]
            frame = frame.tb_next
        at = at.__cause__ or at.__context__
    return "\n".join(shown)


@pytest.mark.usefixtures("quick")
async def test_no_secret_is_in_an_error_or_in_the_log(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    log: pytest.LogCaptureFixture,
) -> None:
    async def finish_twice() -> list[str]:
        attempt = client.start_login()
        query = discord.oauth.press(attempt.url)
        shown = [repr(attempt), f"{attempt}", "%s" % attempt]  # noqa: UP031
        for _ in range(2):
            try:
                shown.append(repr(await client.finish_login(attempt, query)))
            except errors.LoginError as error:
                shown.append(read_shown(error))
        assert attempt.code_verifier is not None
        secrets.update(
            [attempt.state.reveal(), attempt.code_verifier.reveal()]
        )
        secrets.add(query["code"])
        return shown

    secrets = {fake_oauth.SECRET, "access-", "refresh-", "Basic "}
    shown = await finish_twice()
    discord.fail_next(500)
    shown += await finish_twice()
    discord.drop_next(after=True)
    shown += await finish_twice()
    discord.reply_next({"access_token": ["access-9"], "scope": "refresh-9"})
    shown += await finish_twice()
    discord.garble_next()
    shown += await finish_twice()

    shown += [record.getMessage() for record in log.records]
    assert len(shown) > 30
    for text in shown:
        assert not [secret for secret in secrets if secret in text], text
