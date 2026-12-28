"""The login of a website works, and it keeps strangers out."""

from collections.abc import AsyncIterator
import datetime

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import websites
from phobos import errors
from phobos import models
from phobos import oauth
from phobos.restful import transport


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> type[websites.Clock]:
    monkeypatch.setattr(websites.Clock, "passed", datetime.timedelta())
    monkeypatch.setattr(datetime, "datetime", websites.Clock)
    return websites.Clock


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def website(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[oauth.WebLogin]:
    async with websites.make_client(discord.url) as client:
        yield oauth.WebLogin(client, key=websites.KEY)


@pytest.fixture
def visitor() -> websites.Browser:
    return websites.Browser()


# A login from the start to the end.


async def test_somebody_logs_in(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    begun = website.start(visitor.header, return_to="/settings?tab=2")
    assert not discord.calls
    visitor.take(begun.cookies)
    query = discord.oauth.press(begun.url)

    done = await website.finish(visitor.header, query)

    assert done.user.id == 42
    assert done.user.username == "ada"
    assert done.token.scopes == (models.OAuth2Scope.IDENTIFY,)
    assert done.return_to == "/settings?tab=2"
    assert (await done.person.get_current_user()).id == 42

    visitor.take([*done.cookies, website.make_session_cookie(done.user.id)])
    assert {*visitor.cookies} == {websites.SESSION}
    session = website.read_session(visitor.header)
    assert session is not None
    assert session.user_id == 42


async def test_discord_s_page_gets_what_the_login_needs(
    discord: fake_rest.FakeREST, website: oauth.WebLogin
) -> None:
    discord.oauth.press(website.start(None).url)
    discord.oauth.press(
        website.start(None, scopes=["identify", "email"], prompt="consent").url
    )

    first, second = discord.oauth.pages
    assert first["prompt"] == "none"
    assert first["scope"] == "identify"
    assert first["code_challenge_method"] == "S256"
    assert len(first["state"]) == len(first["code_challenge"]) == 43
    assert second["prompt"] == "consent"
    assert second["scope"] == "identify email"
    assert second["state"] != first["state"]
    assert second["code_challenge"] != first["code_challenge"]


async def test_linked_roles_work_although_discord_wants_no_challenge(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    scopes = ["identify", models.OAuth2Scope.ROLE_CONNECTIONS_WRITE]
    begun = website.start(None, scopes=scopes)
    visitor.take(begun.cookies)

    done = await website.finish(visitor.header, discord.oauth.press(begun.url))

    assert "code_challenge" not in discord.oauth.pages[0]
    assert done.user.id == 42


async def test_a_visitor_who_changes_the_link_wakes_nobody_up(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    caplog: pytest.LogCaptureFixture,
) -> None:
    url = visitor.open(website).replace("scope=identify", "scope=email")

    with pytest.raises(errors.LoginError, match="did not accept") as caught:
        await website.finish(visitor.header, discord.oauth.press(url))

    assert type(caught.value) is errors.LoginError
    assert "Nobody can log in" not in caplog.text


async def test_another_server_can_end_the_login(
    discord: fake_rest.FakeREST, visitor: websites.Browser
) -> None:
    query = discord.oauth.press(visitor.open(websites.build(), "/me"))

    async with websites.make_client(discord.url) as other:
        website = oauth.WebLogin(other, key=models.Secret(websites.KEY))
        done = await website.finish(visitor.header, query)

    assert done.return_to == "/me"


async def test_nothing_secret_stands_in_a_repr(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    begun = website.start(None)
    visitor.take(begun.cookies)
    query = discord.oauth.press(begun.url)
    done = await website.finish(visitor.header, query)
    session = website.make_session_cookie(42)

    assert done.token.refresh_token is not None
    shown = repr((website, begun, done, done.person, session))
    for secret in (
        websites.KEY,
        query["state"],
        query["code"],
        *visitor.cookies.values(),
        session.value,
        done.token.access_token.reveal(),
        done.token.refresh_token.reveal(),
    ):
        assert secret not in shown


async def test_the_cookie_does_not_tell_the_code_verifier(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    query = discord.oauth.press(visitor.open(website))
    (cookie,) = visitor.cookies.values()
    await website.finish(visitor.header, query)

    verifier = discord.calls[0].fields["code_verifier"]
    assert verifier not in cookie
    assert verifier not in query["state"]


@pytest.mark.parametrize(
    "callback", [fake_oauth.REDIRECT, "http://localhost:8080/callback"]
)
async def test_the_cookie_of_a_login_is_deleted_by_its_own_rules(
    discord: fake_rest.FakeREST, visitor: websites.Browser, callback: str
) -> None:
    # Without HTTPS, a browser may ignore a secure cookie. Then the old
    # one would stay.
    async with websites.make_client(
        discord.url, redirect_uri=callback
    ) as client:
        website = oauth.WebLogin(client, key=websites.KEY)
        begun = website.start(None)
        visitor.take(begun.cookies)
        query = discord.oauth.press(begun.url)
        done = await website.finish(visitor.header, query)

    [cookie], [deleted] = begun.cookies, done.cookies
    assert deleted.name == cookie.name
    assert deleted.attributes == {**cookie.attributes, "max_age": 0}


# Several tabs and several tries.


async def test_tabs_can_end_in_another_order(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    paths = [f"/{number}" for number in range(6)]
    queries = {
        path: discord.oauth.press(visitor.open(website, path))
        for path in paths
    }
    assert len(visitor.cookies) == 6

    for path in [*paths[3:], *reversed(paths[:3])]:
        done = await website.finish(visitor.header, queries[path])
        assert done.return_to == path
        visitor.take(done.cookies)

    assert not visitor.cookies


async def test_the_oldest_login_goes_when_all_places_are_full(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    clock: type[websites.Clock],
) -> None:
    queries: list[dict[str, str]] = []
    for number in range(9):
        url = visitor.open(website, f"/{number}")
        queries.append(discord.oauth.press(url))
        clock.move(seconds=1)

    assert {*visitor.cookies} == {*websites.PLACES}
    for query in queries[:3]:
        with pytest.raises(
            errors.LoginError, match=websites.STARTED_ELSEWHERE
        ):
            await website.finish(visitor.header, query)
    for number, query in enumerate(queries[3:], start=3):
        done = await website.finish(visitor.header, query)
        assert done.return_to == f"/{number}"


async def test_an_expired_login_makes_room(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    clock: type[websites.Clock],
) -> None:
    # This browser sends old cookies too, as one with a wrong clock may.
    for _ in range(5):
        visitor.open(website)
    clock.move(minutes=10)
    waiting = discord.oauth.press(visitor.open(website, "/waiting"))
    clock.move(seconds=1)

    paths = [f"/{number}" for number in range(5)]
    queries = [
        discord.oauth.press(visitor.open(website, path)) for path in paths
    ]

    for path, query in zip(
        ["/waiting", *paths], [waiting, *queries], strict=True
    ):
        done = await website.finish(visitor.header, query)
        assert done.return_to == path


def test_the_place_of_an_expired_login_is_free(
    visitor: websites.Browser, clock: type[websites.Clock]
) -> None:
    website = websites.build()
    for _ in range(6):
        visitor.open(website)
        clock.move(seconds=1)

    clock.move(minutes=10)
    starts = [website.start(visitor.header) for _ in range(300)]

    # If one still waited, the oldest place would be taken every time.
    names = {begun.cookies[0].name for begun in starts}
    assert names == {*websites.PLACES}


def test_rubbish_in_a_place_makes_room() -> None:
    website, visitor = websites.build(), websites.Browser()
    visitor.cookies = dict.fromkeys(websites.PLACES, "rubbish")

    for left in reversed(range(6)):
        visitor.open(website)
        rubbish = [*visitor.cookies.values()].count("rubbish")
        assert rubbish == left


def test_the_place_is_chosen_by_chance() -> None:
    # Tabs that open at once send the same cookies.
    website = websites.build()
    names = {website.start(None).cookies[0].name for _ in range(300)}

    assert names == {*websites.PLACES}


async def test_the_same_way_back_works_only_once(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    query = discord.oauth.press(visitor.open(website))
    done = await website.finish(visitor.header, query)

    # Two quick clicks send the same cookies.
    with pytest.raises(errors.LoginError, match=websites.USED):
        await website.finish(visitor.header, query)
    # The cookies of the first answer have arrived now.
    visitor.take(done.cookies)
    assert visitor.header is None
    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(visitor.header, query)


async def test_a_reload_helps_after_a_moment_without_discord(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    caplog: pytest.LogCaptureFixture,
) -> None:
    query = discord.oauth.press(visitor.open(website))
    discord.refuse_next(503)

    with pytest.raises(errors.LoginUnavailableError):
        await website.finish(visitor.header, query)
    assert query["code"] not in caplog.text
    assert query["state"] not in caplog.text

    done = await website.finish(visitor.header, query)
    assert done.user.id == 42


async def test_a_login_fails_kindly_if_discord_does_not_say_who_it_is(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "PAUSES", ())
    query = discord.oauth.press(visitor.open(website))
    discord.lag_next(0)  # The token arrives. What comes next does not.
    discord.refuse_next(503)

    with pytest.raises(errors.LoginUnavailableError):
        await website.finish(visitor.header, query)

    assert [call.path for call in discord.calls] == [
        "/oauth2/token",
        "/users/@me",
    ]


async def test_a_website_can_see_why_a_login_failed(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    query = discord.oauth.press(visitor.open(website))
    discord.refuse_next(400, error="invalid_request")

    with pytest.raises(errors.LoginError) as caught:
        await website.finish(visitor.header, query)

    cause = caught.value.__cause__
    assert isinstance(cause, errors.OAuthError)
    assert cause.error == "invalid_request"


# Tricks and strangers.


async def test_another_browser_cannot_end_a_login(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    # The oldest trick: somebody sends a victim their own way back, and
    # the victim is logged in as somebody else.
    query = discord.oauth.press(visitor.open(website))
    victim = websites.Browser()

    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(victim.header, query)
    victim.open(website)
    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(victim.header, query)
    assert not discord.calls


async def test_a_stolen_code_is_worth_nothing_in_another_login(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    stolen = discord.oauth.press(visitor.open(website))
    thief = websites.Browser()
    own = discord.oauth.press(thief.open(website))

    with pytest.raises(errors.LoginError, match=websites.USED):
        await website.finish(thief.header, {**own, "code": stolen["code"]})


@pytest.mark.parametrize("state", [None, "", "x", "é" * 43, "\udc80", "🦊"])
async def test_a_wrong_state_ends_the_login(state: str | None) -> None:
    website, visitor = websites.build(), websites.Browser()
    visitor.open(website)
    query = {"code": "code-1"} | ({} if state is None else {"state": state})

    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(visitor.header, query)


async def test_only_the_person_themselves_can_cancel(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
) -> None:
    query = discord.oauth.press(visitor.open(website), cancel=True)

    with pytest.raises(errors.LoginCancelledError):
        await website.finish(visitor.header, query)
    with pytest.raises(errors.LoginError) as raised:
        await website.finish(visitor.header, {**query, "state": "x"})
    assert not isinstance(raised.value, errors.LoginCancelledError)
    assert not discord.calls


async def test_a_login_may_take_ten_minutes(
    discord: fake_rest.FakeREST,
    website: oauth.WebLogin,
    visitor: websites.Browser,
    clock: type[websites.Clock],
) -> None:
    query = discord.oauth.press(visitor.open(website))
    late = discord.oauth.press(visitor.open(website))

    clock.move(minutes=10)
    assert await website.finish(visitor.header, query)
    clock.move(seconds=1)
    calls = len(discord.calls)
    with pytest.raises(errors.LoginError, match="10 minutes"):
        await website.finish(visitor.header, late)
    assert len(discord.calls) == calls
