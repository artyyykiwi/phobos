"""What tools show that print the variables of a function that failed."""

import asyncio
from collections.abc import AsyncIterator, Callable
import inspect
import pkgutil
from typing import Any

import msgspec
import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import helpers
from oauth import websites
import phobos
from phobos import errors
from phobos import oauth
from phobos import restful
from phobos.restful import transport
from rest import helpers as rest_helpers

SECRET = "top-secret-" + "s" * 40


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


# Mistakes when the program starts.


def make(**settings: Any) -> object:
    values: dict[str, Any] = {
        "client_id": 1234,
        "client_secret": SECRET,
        "redirect_uri": fake_oauth.REDIRECT,
    }
    return oauth.OAuthClient(**values | settings)


WRONG: list[dict[str, Any]] = [
    {"client_id": "phobos"},
    {"client_id": SECRET, "client_secret": "1234"},
    {"client_secret": f"{SECRET}\n"},
    {"is_public": True},
    {"redirect_uri": "http://example.com/callback"},
    {"scopes": "identify"},
]


@pytest.mark.parametrize("settings", WRONG, ids="-".join)
def test_a_wrong_setting_does_not_show_the_client_secret(
    settings: dict[str, Any],
) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        make(**settings)

    assert SECRET not in rest_helpers.show(caught.value)


@pytest.mark.parametrize("key", [SECRET, [SECRET], [SECRET, "short-key"]])
@pytest.mark.parametrize(
    "settings", [{}, {"redirect_uri": None}, {"scopes": ["guilds"]}]
)
def test_a_wrong_website_does_not_show_its_key(
    settings: dict[str, Any], key: str | list[str]
) -> None:
    client: Any = make(**settings)

    with pytest.raises(ValueError, match=r".") as caught:
        # No session is that short, so every case has a mistake.
        oauth.WebLogin(client, key=key, session_lifetime=helpers.WEEK * 0)

    shown = rest_helpers.show(caught.value)
    assert SECRET not in shown
    assert "short-key" not in shown


@pytest.mark.parametrize("key", ["short-key", [SECRET, "short-key"]])
def test_a_key_that_is_too_short_is_not_shown(key: str | list[str]) -> None:
    client: Any = make()

    with pytest.raises(ValueError, match="needs 40 characters") as caught:
        oauth.WebLogin(client, key=key)

    shown = rest_helpers.show(caught.value)
    assert "read_keys: " in shown
    assert SECRET not in shown
    assert "short-key" not in shown


def test_a_token_that_cannot_be_one_is_not_shown() -> None:
    client: Any = make()

    with pytest.raises(ValueError, match="space or a line break") as caught:
        client.person(f"{SECRET}\n")

    assert SECRET not in rest_helpers.show(caught.value)


# Trouble while somebody logs in.


async def begin(
    discord: fake_rest.FakeREST, website: oauth.WebLogin
) -> tuple[str, dict[str, str], list[str]]:
    """Starts a second login of somebody who is logged in.

    Returns:
        The cookies, the way back, and what nobody may see.
    """
    visitor = websites.Browser()
    visitor.take([website.make_session_cookie(42)])
    query = discord.oauth.press(visitor.open(website))
    assert visitor.header is not None
    return (
        visitor.header,
        query,
        [*visitor.cookies.values(), query["state"], query["code"]],
    )


def break_nothing(query: dict[str, str]) -> dict[str, str]:
    return query


def forget_the_code(query: dict[str, str]) -> dict[str, str]:
    return query | {"code": "", "error": "x"}


def change_the_state(query: dict[str, str]) -> dict[str, str]:
    return query | {"state": "another"}


@pytest.mark.parametrize(
    "change", [break_nothing, forget_the_code, change_the_state]
)
async def test_a_login_that_fails_shows_no_cookie_and_no_code(
    discord: fake_rest.FakeREST,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[dict[str, str]], dict[str, str]],
) -> None:
    monkeypatch.setattr(transport, "PAUSES", ())
    async with websites.make_client(discord.url) as client:
        website = oauth.WebLogin(client, key=websites.KEY)
        header, query, hidden = await begin(discord, website)
        discord.fail_next()

        with pytest.raises(errors.LoginError) as caught:
            await website.finish(header, change(query))

    shown = rest_helpers.show(caught.value)
    assert "finish" in shown
    assert not [secret for secret in hidden if secret in shown]


async def test_a_login_without_a_website_shows_no_code_either(
    discord: fake_rest.FakeREST,
) -> None:
    async with helpers.make_client(discord) as client:
        mine, theirs = client.start_login(), client.start_login()
        query = discord.oauth.press(theirs.url)
        with pytest.raises(errors.LoginError) as finished:
            await client.finish_login(mine, query)
        with pytest.raises(errors.LoginError) as read:
            mine.read_code(query)

    for caught, name in ((finished, "finish_login"), (read, "read_code")):
        shown = rest_helpers.show(caught.value)
        assert f"{name}: " in shown
        assert query["state"] not in shown
        assert query["code"] not in shown


def test_a_login_that_cannot_start_shows_no_session() -> None:
    # Somebody who is logged in may start a login for more scopes.
    website = websites.build()
    session = website.make_session_cookie(42)
    header = f"{session.name}={session.value}"

    with pytest.raises(ValueError, match="IDENTIFY") as caught:
        website.start(header, scopes=["email"])

    shown = rest_helpers.show(caught.value)
    assert "start: " in shown
    assert session.value not in shown


async def test_a_time_limit_of_the_website_shows_nothing_either(
    discord: fake_rest.FakeREST,
) -> None:
    async with websites.make_client(discord.url) as client:
        website = oauth.WebLogin(client, key=websites.KEY)
        header, query, hidden = await begin(discord, website)
        discord.lag_next(0.5)

        with pytest.raises(TimeoutError) as caught:
            async with asyncio.timeout(0.05):
                await website.finish(header, query)

    shown = rest_helpers.show(caught.value)
    assert "finish" in shown
    assert not [secret for secret in hidden if secret in shown]
    [call] = discord.calls
    for secret in (
        call.headers["Authorization"].partition(" ")[2],
        call.fields["code_verifier"],
    ):
        assert secret not in shown


# Objects that hide something.


def find_structs() -> list[type[msgspec.Struct]]:
    """Finds every class of data in the package."""
    found: dict[type[msgspec.Struct], None] = {}
    for part in pkgutil.walk_packages(phobos.__path__, "phobos."):
        module = pkgutil.resolve_name(part.name)
        for _, value in inspect.getmembers(module, inspect.isclass):
            if issubclass(value, msgspec.Struct):
                found[value] = None
    return [*found]


def test_who_hides_something_also_hides_it_from_rich() -> None:
    # Rich does not ask for `repr`, because msgspec gives each class a
    # list of all its fields for it.
    hiding = [kind for kind in find_structs() if "__repr__" in vars(kind)]

    assert {oauth.Cookie, oauth.LoginStart, oauth.LoginAttempt} <= {*hiding}
    assert not [
        kind.__name__ for kind in hiding if "__rich_repr__" not in vars(kind)
    ]


def test_rich_shows_no_cookie_and_no_state() -> None:
    website = websites.build()
    begun = website.start(None)
    session = website.make_session_cookie(42)

    shown = repr([*begun.__rich_repr__(), *session.__rich_repr__()])

    assert websites.read_state(begun.url) not in shown
    assert begun.cookies[0].value not in shown
    assert session.value not in shown
    assert websites.SESSION in shown


def test_both_clients_know_the_same_place_of_the_api() -> None:
    kinds = (oauth.OAuthClient, restful.TokenClient, restful.RESTClient)
    places = {
        inspect.signature(kind).parameters["url"].default for kind in kinds
    }

    assert len(places) == 1
