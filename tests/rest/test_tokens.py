"""Getting, renewing and ending the tokens of people."""

import base64
from collections.abc import AsyncIterator, Callable
import datetime
import json
import urllib.parse

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful
from rest import helpers

WEEK = datetime.timedelta(seconds=fake_oauth.WEEK)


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
async def public(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    """A program on the computers of other people. It has no secret."""
    discord.oauth.is_public = True
    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, is_public=True, url=discord.url
    ) as client:
        yield client


def read_basic(call: fake_rest.Call) -> str:
    """Reads the ID and the secret of the app, as a server does."""
    kind, _, text = call.headers["Authorization"].partition(" ")
    assert kind == "Basic"
    return base64.b64decode(text).decode()


# What the calls send, and what comes back.


async def test_a_code_becomes_a_token(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    code = helpers.get_code(discord, scopes="identify email")

    token = await tokens.exchange_code(code, redirect_uri=fake_oauth.REDIRECT)

    (call,) = discord.calls
    assert (call.method, call.path) == ("POST", "/oauth2/token")
    form = "application/x-www-form-urlencoded"
    assert call.headers["Content-Type"] == form
    assert call.fields == {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": fake_oauth.REDIRECT,
    }
    assert call.query == {}
    assert read_basic(call) == "1234:client-secret"
    permit = discord.oauth.find(token.access_token.reveal())
    assert permit is not None
    assert helpers.reveal(token.refresh_token) == permit.refresh
    assert token.type == "Bearer"
    scopes = (models.OAuth2Scope.IDENTIFY, models.OAuth2Scope.EMAIL)
    assert token.scopes == scopes


@pytest.mark.parametrize("hide", [str, models.Secret])
async def test_the_code_verifier_goes_along(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    hide: Callable[[str], str | models.Secret],
) -> None:
    await tokens.exchange_code(
        hide(helpers.get_code(discord, pkce=True)),
        redirect_uri=fake_oauth.REDIRECT,
        code_verifier=hide(helpers.VERIFIER),
    )
    with pytest.raises(errors.OAuthError, match="code_verifier"):
        await tokens.exchange_code(
            hide(helpers.get_code(discord, pkce=True)),
            redirect_uri=fake_oauth.REDIRECT,
            code_verifier=hide("w" * 43),
        )

    assert discord.calls[0].fields["code_verifier"] == helpers.VERIFIER


async def test_an_activity_has_no_redirect_uri(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    permit = fake_oauth.Permit(fake_oauth.ada(), ("identify",))
    discord.oauth.codes["inside"] = fake_oauth.Code(permit, None, None)

    await tokens.exchange_code("inside")

    assert discord.calls[0].fields == {
        "grant_type": "authorization_code",
        "code": "inside",
    }


async def test_strange_signs_in_a_code_add_nothing_to_the_form(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # A visitor can write any code into the address of a website.
    code = "a+b&grant_type=c%20d"
    redirect_uri = "https://example.com/?a=1&b=ö"
    discord.reply_next({"access_token": "new"})

    await tokens.exchange_code(code, redirect_uri=redirect_uri)

    assert discord.calls[0].fields == {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
    }


async def test_a_public_client_names_itself_in_every_form(
    discord: fake_rest.FakeREST, public: restful.TokenClient
) -> None:
    token = await public.exchange_code(
        helpers.get_code(discord, pkce=True),
        redirect_uri=fake_oauth.REDIRECT,
        code_verifier=helpers.VERIFIER,
    )
    await public.revoke_token(await public.refresh_token(token))

    assert len(discord.calls) == 3
    for call in discord.calls:
        assert call.fields["client_id"] == "1234"
        assert "Authorization" not in call.headers
    assert discord.oauth.permits == []


async def test_a_public_client_cannot_ask_for_its_owner(
    discord: fake_rest.FakeREST, public: restful.TokenClient
) -> None:
    with pytest.raises(ValueError, match="public client"):
        await public.get_client_credentials_token(["identify"])

    assert discord.calls == []


async def test_the_owner_gets_a_token_without_a_page(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    token = await tokens.get_client_credentials_token(
        [
            models.OAuth2Scope.IDENTIFY,
            models.OAuth2Scope.APPLICATIONS_COMMANDS_UPDATE,
            "new.scope",
        ]
    )

    assert discord.calls[0].fields == {
        "grant_type": "client_credentials",
        "scope": "identify applications.commands.update new.scope",
    }
    assert read_basic(discord.calls[0]) == "1234:client-secret"
    assert token.refresh_token is None
    assert (await tokens.person(token).get_current_user()).id == 42


async def test_a_refresh_gives_a_new_pair(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    old = await helpers.exchange(discord, tokens)

    new = await tokens.refresh_token(old)

    call = discord.calls[1]
    assert (call.method, call.path) == ("POST", "/oauth2/token")
    assert call.fields == {
        "grant_type": "refresh_token",
        "refresh_token": helpers.reveal(old.refresh_token),
    }
    assert read_basic(call) == "1234:client-secret"
    assert new.access_token != old.access_token
    assert new.refresh_token != old.refresh_token
    assert discord.oauth.find(new.access_token.reveal()) is not None
    assert discord.oauth.find(old.access_token.reveal()) is None


async def test_a_refresh_keeps_the_server_and_the_webhook(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Discord sends both only for the code.
    discord.oauth.guild = {"id": "99", "name": "Cats"}
    first = await tokens.exchange_code(
        helpers.get_code(discord, scopes="identify bot"),
        redirect_uri=fake_oauth.REDIRECT,
    )
    url = models.Secret(discord.webhook_url)
    webhook = models.Webhook(id=models.Snowflake(77), url=url)

    second = await tokens.refresh_token(models.replace(first, webhook=webhook))

    assert second.guild is not None
    assert (second.guild.id, second.guild.name) == (99, "Cats")
    assert second.webhook is not None
    assert second.webhook.url == url


async def test_without_a_new_refresh_token_the_old_one_stays(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.reply_next({"access_token": "new", "expires_in": 60})

    token = await tokens.refresh_token(helpers.OLD)

    assert token.access_token.reveal() == "new"
    assert token.refresh_token == helpers.OLD.refresh_token


async def test_a_token_knows_when_it_ends(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    discord.lag_next(0.2, after=True)

    before = datetime.datetime.now(datetime.UTC)
    token = await helpers.exchange(discord, tokens)

    assert token.expires_in == fake_oauth.WEEK
    assert token.expires_at is not None
    # It must not seem to last longer than it does. So the time that
    # Discord took does not count.
    late = token.expires_at - before - WEEK
    assert datetime.timedelta(0) <= late < datetime.timedelta(seconds=0.2)


async def test_an_end_that_discord_names_or_leaves_out_stays(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    moment = datetime.datetime(2030, 1, 2, tzinfo=datetime.UTC)
    named = {"expires_at_s": int(moment.timestamp()), "expires_in": 5}
    discord.reply_next({"access_token": "a", **named}, {"access_token": "b"})

    first = await tokens.exchange_code("a-code")
    second = await tokens.exchange_code("a-code")

    assert first.expires_at == moment
    assert second.expires_at is None


async def test_revoke_ends_everything_that_the_person_allowed(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    first = await helpers.exchange(discord, tokens)
    second = await helpers.exchange(discord, tokens)

    await tokens.revoke_token(second)

    call = discord.calls[-1]
    assert (call.method, call.path) == ("POST", "/oauth2/token/revoke")
    # The access token may have ended already.
    assert call.fields == {"token": helpers.reveal(second.refresh_token)}
    assert read_basic(call) == "1234:client-secret"
    with pytest.raises(errors.LoginNeededError):
        await tokens.refresh_token(first)

    await tokens.revoke_token(second)  # A second time does no harm.


async def test_a_token_that_nobody_can_renew_is_revoked_by_itself(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    token = await tokens.get_client_credentials_token(["identify"])

    await tokens.revoke_token(token)

    assert discord.calls[1].fields == {"token": token.access_token.reveal()}
    assert discord.oauth.permits == []


# Discord refuses.


async def test_a_used_refresh_token_means_a_new_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    old = await helpers.exchange(discord, tokens)
    await tokens.refresh_token(old)

    with pytest.raises(errors.LoginNeededError) as caught:
        await tokens.refresh_token(old)

    assert isinstance(caught.value, errors.UnauthorizedError)
    assert caught.value.status == 400
    text = str(caught.value)
    assert text.startswith("POST /oauth2/token: 400. invalid_grant: ")
    assert text.endswith("Ask the person to log in again.")


async def test_other_problems_of_a_refresh_are_not_about_the_person(
    discord: fake_rest.FakeREST,
) -> None:
    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, "wrong", url=discord.url
    ) as tokens:
        with pytest.raises(errors.OAuthError) as caught:
            await tokens.refresh_token(helpers.OLD)

    assert not isinstance(caught.value, errors.UnauthorizedError)
    assert caught.value.error == "invalid_client"
    assert caught.value.status == 401


@pytest.mark.parametrize(
    "problem", ["unauthorized_client", "invalid_request", "something_new"]
)
async def test_only_a_dead_token_means_a_new_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, problem: str
) -> None:
    # A website may delete the token when a person has to log in again.
    # One wrong switch on Discord's page must not cost it everybody.
    discord.refuse_next(400, error=problem)

    with pytest.raises(errors.OAuthError) as caught:
        await tokens.refresh_token(helpers.OLD)

    assert caught.value.error == problem


async def test_a_used_code_is_an_error_but_no_missing_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    code = helpers.get_code(discord)
    await tokens.exchange_code(code, redirect_uri=fake_oauth.REDIRECT)

    with pytest.raises(errors.OAuthError, match="only once") as caught:
        await tokens.exchange_code(code, redirect_uri=fake_oauth.REDIRECT)

    assert caught.value.error == "invalid_grant"
    assert (caught.value.status, caught.value.code) == (400, 0)


@pytest.mark.parametrize(
    ("problem", "advice"),
    [
        ("invalid_client", "The client ID or the client secret is wrong"),
        ("invalid_scope", "may not ask for one of the scopes"),
        ("unauthorized_client", "`Public Client` must be on"),
        ("something_new", ""),
    ],
)
async def test_an_error_says_what_to_do(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    problem: str,
    advice: str,
) -> None:
    discord.refuse_next(400, error=problem)

    with pytest.raises(errors.OAuthError) as caught:
        await tokens.exchange_code("a-code")

    assert caught.value.error == caught.value.text == problem
    text = str(caught.value)
    assert text.startswith(f"POST /oauth2/token: 400. {problem}.")
    assert advice in text
    assert "DISCORD_TOKEN" not in text


async def test_a_token_without_a_refresh_token_cannot_be_renewed(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    with pytest.raises(ValueError, match="log in again"):
        await tokens.refresh_token(
            models.replace(helpers.OLD, refresh_token=None)
        )

    assert discord.calls == []


# The client ID and the client secret.


def test_the_client_id_may_be_text() -> None:
    client = restful.TokenClient("1234", fake_oauth.SECRET)

    assert client.client_id == 1234
    assert not client.is_public


@pytest.mark.parametrize("client_id", ["", "phobos", "12 34", "1234\n", "-5"])
def test_a_client_id_is_a_number(client_id: str) -> None:
    with pytest.raises(ValueError, match="client ID is a number"):
        restful.TokenClient(client_id, fake_oauth.SECRET)


@pytest.mark.parametrize("client_secret", [None, "", models.Secret("")])
def test_a_missing_secret_is_found_at_once(
    client_secret: str | models.Secret | None,
) -> None:
    with pytest.raises(ValueError, match=r"missing.*is_public=True"):
        restful.TokenClient(1234, client_secret)


def test_a_public_client_has_no_secret() -> None:
    with pytest.raises(ValueError, match="Leave out one") as caught:
        restful.TokenClient(1234, "top-secret", is_public=True)

    assert "top-secret" not in helpers.show(caught.value)


@pytest.mark.parametrize("client_secret", ["top secret", "top-secret\n"])
def test_a_broken_secret_raises_and_is_not_shown(client_secret: str) -> None:
    with pytest.raises(ValueError, match="space or a line break") as caught:
        restful.TokenClient(1234, client_secret)

    assert client_secret.strip() not in helpers.show(caught.value)


def test_a_wrong_client_id_does_not_show_the_secret() -> None:
    with pytest.raises(ValueError, match="client ID") as caught:
        restful.TokenClient("phobos", "top-secret")

    assert "top-secret" not in helpers.show(caught.value)


def test_a_secret_in_the_place_of_the_id_is_not_shown() -> None:
    with pytest.raises(ValueError, match="client ID") as caught:
        restful.TokenClient("top-secret", "1234")

    assert "top-secret" not in helpers.show(caught.value)


async def test_strange_signs_in_a_secret_arrive(
    discord: fake_rest.FakeREST,
) -> None:
    discord.reply_next({"access_token": "new"})
    async with restful.TokenClient(1234, "ö:%+/", url=discord.url) as tokens:
        await tokens.exchange_code("a-code")

    # RFC 6749 wants the form for web addresses inside of Base64.
    name, _, secret = read_basic(discord.calls[0]).partition(":")
    assert name == "1234"
    assert ":" not in secret
    assert urllib.parse.unquote_plus(secret) == "ö:%+/"


async def test_a_code_that_is_no_text_is_only_a_wrong_code(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # Everybody can send this JSON to the page of an activity.
    code = json.loads(r'{"code": "\ud800"}')["code"]

    with pytest.raises(errors.OAuthError, match="invalid_grant"):
        await tokens.exchange_code(code)

    assert len(discord.calls) == 1
