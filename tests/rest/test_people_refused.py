"""What happens when Discord refuses the token of a person."""

import asyncio
from collections.abc import AsyncIterator, Callable
import logging

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful
from phobos.restful import transport
from rest import helpers

ADVICE = "Renew it, or ask them to log in again."


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "good", "better")
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


def list_tokens(discord: fake_rest.FakeREST) -> list[str]:
    """Lists the token of each call that arrived."""
    return [
        call.headers["Authorization"].removeprefix("Bearer ")
        for call in discord.calls
    ]


# One new token, and never a second one.


async def test_after_a_401_a_new_token_makes_the_same_call(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    source = helpers.Source("old", "good")
    # This does not say if the token is dead, or if the call wants the
    # token of a bot. So the second call asks for the token itself.
    for _ in range(2):
        discord.refuse_next(401, 0, "401: Unauthorized")
    discord.reply_next({})
    person = tokens.person(source)

    await person.update_current_user_application_role_connection(
        9, platform_name="Cats"
    )

    assert list_tokens(discord) == ["old", "old", "good"]
    assert source.dead == [models.Secret("old")]
    first, question, second = discord.calls
    assert (question.method, question.path) == ("GET", "/oauth2/@me")
    assert (first.method, first.path) == (second.method, second.path)
    assert first.json == second.json == {"platform_name": "Cats"}
    # The next call starts with the new one.
    await person.get_current_user()
    assert list_tokens(discord) == ["old", "old", "good", "good"]
    assert len(source.dead) == 1


async def test_a_new_token_that_fails_too_ends_the_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # The account is blocked, so each new token is worthless.
    source = helpers.Source("one", "two", "three", "four")

    with pytest.raises(errors.LoginNeededError) as caught:
        await tokens.person(source).get_current_user()

    assert list_tokens(discord) == ["one", "two"]
    assert source.dead == [models.Secret("one")]
    assert caught.value.status == 401
    assert str(caught.value) == (
        "GET /users/@me: 401. Unauthorized. Ask the person to log in again."
    )


async def test_the_same_token_again_is_not_even_tried(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    source = helpers.Source("old", "old")

    with pytest.raises(errors.LoginNeededError):
        await tokens.person(source).get_current_user()

    assert list_tokens(discord) == ["old"]


async def test_without_a_new_token_the_person_has_to_log_in(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    source = helpers.Source("old")

    with pytest.raises(errors.LoginNeededError) as caught:
        await tokens.person(source).get_current_user()

    assert len(source.dead) == 1
    assert len(discord.calls) == 1
    assert str(caught.value) == (
        "GET /users/@me: 401. Unauthorized. Ask the person to log in again."
    )


async def test_an_error_of_the_source_arrives_as_it_is(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    class Broken(helpers.Source):
        async def replace_token(
            self, dead: models.Secret
        ) -> models.Secret | None:
            raise LookupError("The database is away.")

    with pytest.raises(LookupError, match="database") as caught:
        await tokens.person(Broken("old")).get_current_user()

    # The 401 is no part of this problem.
    assert caught.value.__context__ is None
    assert len(discord.calls) == 1


@pytest.mark.parametrize("status", [401, 403])
async def test_the_code_for_an_old_token_counts_and_not_the_status(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, status: int
) -> None:
    source = helpers.Source("better", "good")
    discord.refuse_next(status, 50025, "Invalid OAuth2 access token")

    user = await tokens.person(source).get_current_user()

    assert user.username == "good"
    assert list_tokens(discord) == ["better", "good"]


# A dead token stays dead.


async def test_a_dead_token_reaches_discord_only_once(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    person = tokens.person("old")

    for client in (person, person, tokens.person("old")):
        with pytest.raises(errors.UnauthorizedError, match=ADVICE):
            await client.get_current_user()
        # Each call says its own name, and not that of the first one.
        with pytest.raises(errors.UnauthorizedError, match="GET /oauth2/@me"):
            await client.get_current_authorization_information()

    assert len(discord.calls) == 1
    # Somebody else can go on.
    await tokens.person("good").get_current_user()


async def test_a_dead_token_that_asks_about_itself_is_refused_once(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    # The question whether the token still works would be the same call.
    with pytest.raises(errors.UnauthorizedError, match=ADVICE):
        await tokens.person("old").get_current_authorization_information()

    assert len(discord.calls) == 1


async def test_a_dead_token_also_stops_the_calls_that_wait(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    results = await asyncio.gather(
        *(tokens.person("old").get_current_user() for _ in range(10)),
        return_exceptions=True,
    )

    assert {type(result) for result in results} == {errors.UnauthorizedError}
    assert len(discord.calls) == 1


async def test_a_source_that_goes_back_to_a_dead_token_is_asked_again(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    with pytest.raises(errors.UnauthorizedError):
        await tokens.person("old").get_current_user()

    user = await tokens.person(
        helpers.Source("old", "good")
    ).get_current_user()

    assert user.username == "good"
    assert list_tokens(discord) == ["old", "good"]


async def test_the_old_token_of_a_person_stops_no_login(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    with pytest.raises(errors.UnauthorizedError):
        await tokens.person("old").get_current_user()

    token = await tokens.get_client_credentials_token(["identify"])
    await tokens.person(token).get_current_user()


# What a person did not allow.


@pytest.mark.parametrize("status", [401, 403])
async def test_a_missing_scope_does_not_renew_or_stop_anything(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient, status: int
) -> None:
    source = helpers.Source("good", "better")
    person = tokens.person(source)
    discord.refuse_next(status, 50026, "Missing required OAuth2 scope")

    with pytest.raises(errors.MissingScopeError) as caught:
        await person.get_current_user_connections()

    assert isinstance(caught.value, errors.ForbiddenError)
    assert (caught.value.status, caught.value.code) == (status, 50026)
    assert "Ask for the scope that this needs" in str(caught.value)
    assert source.dead == []
    await person.get_current_user()
    assert list_tokens(discord) == ["good", "good"]


async def test_a_token_without_identify_cannot_name_the_person(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    helpers.allow(discord, "guest", scopes="guilds")

    with pytest.raises(errors.MissingScopeError):
        await tokens.person("guest").get_current_user()


async def test_a_403_speaks_of_the_person_and_not_of_the_bot(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    person = tokens.person(helpers.Source("good", "better"))
    discord.refuse_next(403, 50013, "Missing Permissions")

    with pytest.raises(errors.ForbiddenError) as caught:
        await person.edit_application_command_permissions(
            9, 20, 3, permissions=[]
        )

    assert not isinstance(caught.value, errors.MissingScopeError)
    assert (caught.value.status, caught.value.code) == (403, 50013)
    assert caught.value.text == "Missing Permissions"
    assert "The person did not allow this" in str(caught.value)
    assert "bot" not in str(caught.value)
    await person.get_current_user()
    assert list_tokens(discord) == ["good", "good"]


# What stays hidden.


async def test_the_token_of_a_person_is_never_shown(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    names = ["one", "two", "three", "four", "five", "six", "seven", "eight"]
    secrets = [f"secret-{name}" for name in names]
    helpers.allow(discord, *secrets[:-2])
    shown: list[str] = []

    accidents: list[Callable[[], None]] = [
        lambda: discord.refuse_next(403, 50026, "Missing scope"),
        lambda: discord.refuse_next(403, 50013, "Missing Permissions"),
        lambda: discord.slow_next(60),
        lambda: helpers.repeat(discord.garble_next, 2),
        lambda: helpers.repeat(discord.fail_next, 2),
        lambda: discord.reply_next({"id": "secret"}),
        # Discord does not know the last two.
        lambda: discord.refuse_next(401, 50025, "Invalid token"),
        lambda: discord.lag_next(0),
    ]

    for secret, accident in zip(secrets, accidents, strict=True):
        accident()
        source = helpers.Source(secret)
        person = tokens.person(source)
        with pytest.raises(errors.PhobosError) as caught:
            await person.get_current_user()
        shown += [helpers.show(caught.value), repr(person), f"{vars(person)}"]
    source = helpers.Source("secret-seven", "secret-eight")
    with pytest.raises(errors.LoginNeededError) as ended:
        await tokens.person(source).get_current_user()
    shown += [helpers.show(ended.value), caplog.text, repr(vars(tokens))]

    assert "GET /users/@me" in caplog.text
    assert not [text for text in shown if "secret-" in text]


async def test_a_broken_reason_leaves_no_token_in_a_variable(
    tokens: restful.TokenClient,
) -> None:
    # Half of an emoji. A text that somebody cuts can end like this.
    with pytest.raises(UnicodeEncodeError) as caught:
        await tokens.person("top-secret").request(
            "PUT", "/users/@me", reason="\ud83d"
        )

    assert "top-secret" not in helpers.show(caught.value)


async def test_a_redirect_does_not_get_the_token(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    refused = fake_rest.RefusedError(
        302, 0, "", headers={"Location": f"{discord.url}/users/@me"}
    )
    discord.accidents.append(fake_rest.Accident(refused=refused))

    with pytest.raises(errors.HTTPError):
        await tokens.person("good").get_current_user()

    assert len(discord.calls) == 1


async def test_a_path_with_its_own_token_does_not_get_another(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    path = f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}"

    await tokens.person("good").request("POST", path, json={"content": "x"})

    assert "Authorization" not in discord.calls[0].headers
