"""Calls for a person, with their token."""

import asyncio
from collections.abc import AsyncIterator, Mapping
import datetime
from typing import Any

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import permissions
from phobos import restful
from rest import helpers

APP = 9
ROLE_CONNECTION = f"/users/@me/applications/{APP}/role-connection"


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "ada", "bob")
        yield server


@pytest.fixture
async def tokens(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[restful.TokenClient]:
    async with helpers.make_client(discord) as client:
        yield client


@pytest.fixture
def ada(tokens: restful.TokenClient) -> restful.PersonClient:
    return tokens.person("ada")


# What the calls send, and what comes back.


async def test_a_call_carries_the_token_of_the_person(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    user = await ada.get_current_user()

    assert (user.id, user.username, user.email) == (42, "ada", None)
    (call,) = discord.calls
    assert (call.method, call.path) == ("GET", "/users/@me")
    assert call.headers["Authorization"] == "Bearer ada"


async def test_the_address_comes_with_its_scope(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    helpers.allow(discord, "cleo", scopes="identify email")

    user = await tokens.person("cleo").get_current_user()

    assert (user.email, user.verified) == ("ada@example.com", True)


async def test_the_servers_say_what_the_person_may_do(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    cats = {
        "id": "20",
        "name": "Cats",
        "owner": True,
        "permissions": "8",
        "approximate_member_count": 5,
    }
    discord.reply_next([cats], [])

    (guild,) = await ada.get_current_user_guilds(with_counts=True)
    assert await ada.get_current_user_guilds() == []

    assert (guild.id, guild.name, guild.owner) == (20, "Cats", True)
    assert guild.permissions == permissions.Permissions.ADMINISTRATOR
    assert guild.approximate_member_count == 5
    counted, plain = discord.calls
    assert counted.path == plain.path == "/users/@me/guilds"
    assert (counted.query, plain.query) == ({"with_counts": "true"}, {})


async def test_a_member_has_the_roles_of_one_server(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next(
        {"user": {"id": "42", "username": "ada"}, "roles": ["5"]}
    )

    member = await ada.get_current_user_guild_member(20)

    assert member.user is not None
    assert (member.user.id, member.roles) == (42, (5,))
    assert discord.calls[0].path == "/users/@me/guilds/20/member"


async def test_a_member_knows_its_server(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    # Discord does not say it in the answer, but the path does.
    ada_there = {"user": {"id": "42", "username": "ada"}, "avatar": "abc"}
    discord.reply_next(ada_there)

    member = await ada.get_current_user_guild_member(20)

    assert member.guild_id == 20
    url = member.find_avatar_url()
    assert url is not None
    assert "/guilds/20/users/42/avatars/abc" in url


async def test_a_person_who_is_not_in_the_server_is_not_found(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.refuse_next(404, 10004, "Unknown Guild")

    with pytest.raises(errors.NotFoundError, match="Unknown Guild"):
        await ada.get_current_user_guild_member(20)


async def test_the_linked_accounts_come_back(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next(
        [{"id": "x-1", "name": "ada", "type": "github", "verified": True}]
    )

    (account,) = await ada.get_current_user_connections()

    assert (account.id, account.name, account.verified) == ("x-1", "ada", True)
    assert account.type == "github"
    assert discord.calls[0].path == "/users/@me/connections"


async def test_what_a_person_bought_can_be_searched(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next([{"id": "7", "sku_id": "1", "consumed": False}], [])

    (bought,) = await ada.get_current_user_application_entitlements(
        APP, sku_ids=[1, 2], exclude_consumed=True
    )
    await ada.get_current_user_application_entitlements(APP)

    assert (bought.id, bought.sku_id) == (7, 1)
    some, everything = discord.calls
    assert some.path == f"/users/@me/applications/{APP}/entitlements"
    assert some.query == {"sku_ids": "1,2", "exclude_consumed": "true"}
    assert everything.query == {}


async def test_no_things_to_look_for_are_a_mistake(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    with pytest.raises(ValueError, match="`sku_ids` is an empty list"):
        await ada.get_current_user_application_entitlements(APP, sku_ids=[])

    assert discord.calls == []


async def test_an_app_tells_discord_about_a_person(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    told = {"platform_name": "Cats", "metadata": {"level": "7"}}
    discord.reply_next(told, told, None)

    new = await ada.update_current_user_application_role_connection(
        APP,
        platform_name="Cats",
        platform_username=None,
        metadata={"level": 7},
    )
    old = await ada.get_current_user_application_role_connection(APP)
    await ada.delete_current_user_application_role_connection(APP)

    assert new == old
    assert (new.platform_name, new.metadata) == ("Cats", {"level": "7"})
    assert [call.method for call in discord.calls] == ["PUT", "GET", "DELETE"]
    assert {call.path for call in discord.calls} == {ROLE_CONNECTION}
    assert discord.calls[0].json == told | {"platform_username": None}


NOON = datetime.datetime(2026, 12, 28, 12, tzinfo=datetime.UTC)


@pytest.mark.parametrize(
    ("metadata", "sent"),
    [
        (
            {"yes": True, "no": False, "one": 1, "zero": 0, "less": -3},
            {"yes": "1", "no": "0", "one": "1", "zero": "0", "less": "-3"},
        ),
        ({"since": NOON}, {"since": "2026-12-28T12:00:00+00:00"}),
        (
            {"text": "as it is", "options": "a"},
            {"text": "as it is", "options": "a"},
        ),
        ({}, {}),
        (None, None),
    ],
)
async def test_the_values_for_a_role_become_text(
    discord: fake_rest.FakeREST,
    ada: restful.PersonClient,
    metadata: Mapping[str, str | int | datetime.datetime] | None,
    sent: dict[str, str] | None,
) -> None:
    discord.reply_next({}, {})

    await ada.update_current_user_application_role_connection(
        APP, metadata=metadata
    )
    await ada.update_current_user_application_role_connection(APP)

    assert [call.json for call in discord.calls] == [{"metadata": sent}, {}]


async def test_a_time_for_a_role_needs_a_time_zone(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    with pytest.raises(ValueError, match="`since` has no time zone"):
        await ada.update_current_user_application_role_connection(
            APP, metadata={"since": NOON.replace(tzinfo=None)}
        )

    assert discord.calls == []


async def test_a_token_says_what_it_is_good_for(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next(
        {
            "application": {"id": "1234", "name": "Cats"},
            "scopes": ["identify"],
            "expires": NOON.isoformat(),
            "user": {"id": "42", "username": "ada"},
        }
    )

    information = await ada.get_current_authorization_information()

    assert information.application is not None
    assert information.application.id == 1234
    assert information.scopes == (models.OAuth2Scope.IDENTIFY,)
    assert information.expires == NOON
    assert information.user is not None
    assert information.user.id == 42
    assert discord.calls[0].path == "/oauth2/@me"


async def test_a_person_changes_who_can_use_a_command(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    mods: dict[str, Any] = {"id": "50", "type": 1, "permission": True}
    discord.reply_next({"id": "3", "permissions": [mods]})

    changed = await ada.edit_application_command_permissions(
        APP,
        20,
        3,
        permissions=[
            models.ApplicationCommandPermissions(
                id=models.Snowflake(50),
                type=models.ApplicationCommandPermissionType.ROLE,
                permission=True,
            )
        ],
    )

    assert changed.permissions[0].id == 50
    (call,) = discord.calls
    path = f"/applications/{APP}/guilds/20/commands/3/permissions"
    assert (call.method, call.path) == ("PUT", path)
    assert call.json == {"permissions": [mods]}


async def test_any_other_call_works_too(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next({"sub": "42"})

    raw = await ada.request("GET", "/oauth2/userinfo", query={"x": True})

    assert raw == b'{"sub": "42"}'
    assert discord.calls[0].query == {"x": "true"}
    assert discord.calls[0].headers["Authorization"] == "Bearer ada"


async def test_what_comes_back_cannot_act_without_a_bot(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    discord.reply_next([{"id": "20", "name": "Cats"}], None)

    (guild,) = await ada.get_current_user_guilds()
    with pytest.raises(errors.NotConnectedError, match=r"models\.connect"):
        await guild.leave()
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        await models.connect(guild, bot).leave()

    call = discord.calls[1]
    assert (call.method, call.path) == ("DELETE", "/users/@me/guilds/20")
    assert call.headers["Authorization"] == f"Bot {fake_rest.TOKEN}"


# What can be a token.


@pytest.mark.parametrize(
    "token",
    [
        "ada",
        models.Secret("ada"),
        models.AccessToken(access_token=models.Secret("ada")),
        helpers.Source("ada"),
    ],
    ids=["text", "secret", "token", "source"],
)
@pytest.mark.parametrize("shares", [True, False])
async def test_every_form_of_a_token_works(
    discord: fake_rest.FakeREST,
    tokens: restful.TokenClient,
    token: str | models.Secret | models.AccessToken | restful.TokenSource,
    shares: bool,
) -> None:
    person = (
        tokens.person(token)
        if shares
        else restful.PersonClient(token, url=discord.url)
    )

    async with person:
        user = await person.get_current_user()
        secret = await person.get_access_token()

    assert user.username == "ada"
    assert secret == models.Secret("ada")


class HalfASource:
    """It cannot renew a token, and does not say so."""

    async def get_token(self) -> models.Secret:
        return models.Secret("ada")


@pytest.mark.parametrize(
    "token",
    [None, 5, b"ada", {"access_token": "ada"}, HalfASource()],
    ids=["none", "number", "bytes", "raw", "half"],
)
def test_other_things_are_no_token(
    tokens: restful.TokenClient, token: Any
) -> None:
    kind = type(token).__name__
    with pytest.raises(ValueError, match=f"{kind} is no token") as caught:
        restful.PersonClient(token)
    assert "ada" not in str(caught.value)
    with pytest.raises(ValueError, match=f"{kind} is no token"):
        tokens.person(token)


@pytest.mark.parametrize("token", ["", "top secret", "top-secret\n"])
def test_a_broken_token_raises_at_once(token: str) -> None:
    forms: list[str | models.Secret | models.AccessToken] = [
        token,
        models.Secret(token),
        models.AccessToken(access_token=models.Secret(token)),
    ]
    for form in forms:
        with pytest.raises(ValueError, match="access token") as caught:
            restful.PersonClient(form)
        shown = helpers.show(caught.value)
        assert "top secret" not in shown
        assert "top-secret" not in shown


def test_a_broken_token_is_not_shown_by_the_client_of_the_app() -> None:
    tokens = restful.TokenClient(1234, "a-secret")

    with pytest.raises(ValueError, match="access token") as caught:
        tokens.person("top secret")

    assert "top secret" not in helpers.show(caught.value)


def test_the_answer_of_discord_as_it_was_is_not_shown() -> None:
    # Somebody who keeps the JSON may forget to read it with `models`.
    raw: Any = {"access_token": "top-secret"}

    with pytest.raises(ValueError, match="dict is no token") as caught:
        restful.PersonClient(raw)

    assert "top-secret" not in helpers.show(caught.value)


# Connections.


async def test_a_client_of_its_own_opens_and_closes(
    discord: fake_rest.FakeREST,
) -> None:
    person = restful.PersonClient("ada", url=f"{discord.url}/")

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await person.get_current_user()
    for _ in range(2):  # A closed one can be opened again.
        async with person:
            await person.get_current_user()
            with pytest.raises(errors.AlreadyUsedError):
                await person.__aenter__()
    with pytest.raises(errors.NotConnectedError, match="async with"):
        await person.get_current_user()

    assert len(discord.calls) == 2


async def test_a_guest_never_closes_the_connections(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> None:
    ada = tokens.person("ada")
    bob = tokens.person("bob")

    async with ada, ada:
        await ada.get_current_user()
    names = [
        (await person.get_current_user()).username for person in (ada, bob)
    ]

    assert names == ["ada", "bob"]
    # The client of the app still works too.
    await tokens.get_client_credentials_token(["identify"])


async def test_a_guest_works_as_long_as_its_host(
    discord: fake_rest.FakeREST,
) -> None:
    host = helpers.make_client(discord)
    ada = host.person("ada")

    with pytest.raises(errors.NotConnectedError):
        await ada.get_current_user()
    async with host:
        await ada.get_current_user()
    with pytest.raises(errors.NotConnectedError):
        async with ada:
            await ada.get_current_user()

    assert len(discord.calls) == 1


async def test_a_person_from_another_event_loop_says_so(
    discord: fake_rest.FakeREST, ada: restful.PersonClient
) -> None:
    async def read() -> None:
        await ada.get_current_user()

    with pytest.raises(errors.NotConnectedError, match="another event loop"):
        await asyncio.to_thread(asyncio.run, read())

    assert discord.calls == []
    await ada.get_current_user()  # Here it still works.


async def test_a_cookie_of_one_person_does_not_reach_another(
    discord: fake_rest.FakeREST,
) -> None:
    refused = fake_rest.RefusedError(
        404, 0, "", headers={"Set-Cookie": "who=ada"}
    )
    # An address without a name would get no cookie from anybody.
    url = discord.url.replace("127.0.0.1", "localhost")

    async with restful.TokenClient(1234, "a-secret", url=url) as tokens:
        discord.accidents.append(fake_rest.Accident(refused=refused))
        with pytest.raises(errors.NotFoundError):
            await tokens.person("ada").get_current_user()
        await tokens.person("bob").get_current_user()
    async with restful.PersonClient("ada", url=url) as person:
        discord.accidents.append(fake_rest.Accident(refused=refused))
        with pytest.raises(errors.NotFoundError):
            await person.get_current_user()
        await person.get_current_user()

    assert ["Cookie" in call.headers for call in discord.calls] == [False] * 4
