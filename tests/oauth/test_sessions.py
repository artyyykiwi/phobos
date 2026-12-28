"""People stay logged in, and the key of the website can change."""

from collections.abc import AsyncIterator, Sequence
import datetime
import secrets
from typing import Any

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from oauth import websites
from phobos import errors
from phobos import models
from phobos import oauth

SESSION = websites.SESSION
OLD_KEY = "o" * 43
NEW_KEY = "n" * 43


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
async def client(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[oauth.OAuthClient]:
    async with websites.make_client(discord.url) as opened:
        yield opened


def log_in(website: oauth.WebLogin, user_id: int = 42) -> str:
    """Returns the header of somebody who has logged in."""
    cookie = website.make_session_cookie(user_id)
    return f"theme=dark; {cookie.name}={cookie.value}"


# Sessions.


def test_a_session_says_who_it_is_and_since_when(
    clock: type[websites.Clock],
) -> None:
    website = websites.build()
    header = log_in(website, 2**64 - 1)
    started_at = clock.now(datetime.UTC)
    clock.move(days=3)

    session = website.read_session(header)

    assert session == oauth.Session(
        user_id=models.Snowflake(2**64 - 1), started_at=started_at
    )


@pytest.mark.parametrize(
    "header", [None, "", "theme=dark", SESSION, f"{SESSION}=", f"{SESSION}=."]
)
def test_nobody_is_logged_in_without_the_cookie(header: str | None) -> None:
    website = websites.build()

    assert website.read_session(header) is None
    assert not {
        cookie.name for cookie in website.make_logout_cookies(header)
    } - {SESSION}


def test_a_session_ends_even_if_the_browser_keeps_the_cookie(
    clock: type[websites.Clock],
) -> None:
    website = websites.build()
    header = log_in(website)

    clock.move(days=7)
    assert website.read_session(header)
    clock.move(seconds=1)
    assert website.read_session(header) is None


def test_a_shorter_lifetime_counts_for_old_sessions_too(
    clock: type[websites.Clock],
) -> None:
    header = log_in(websites.build())
    strict = websites.build(lifetime=datetime.timedelta(hours=1))
    assert strict.make_session_cookie(42).attributes["max_age"] == 3600

    clock.move(minutes=59)
    assert strict.read_session(header)
    clock.move(minutes=2)
    assert strict.read_session(header) is None


def test_logging_out_deletes_what_the_browser_has() -> None:
    website, visitor = websites.build(), websites.Browser()
    visitor.open(website)
    visitor.open(website)
    visitor.take([website.make_session_cookie(42)])
    visitor.cookies["theme"] = "dark"

    sent = {*visitor.cookies}
    cookies = website.make_logout_cookies(visitor.header)
    visitor.take(cookies)

    # Another website can send this too, but without the cookies. Then
    # nobody may be logged out.
    assert website.make_logout_cookies(None) == ()
    assert website.make_logout_cookies("theme=dark") == ()
    assert {cookie.name for cookie in cookies} == sent - {"theme"}
    assert visitor.cookies == {"theme": "dark"}


def test_logging_out_also_deletes_a_cookie_that_is_there_twice() -> None:
    # Nobody knows which one is real, so nobody is logged in. But when
    # the planted one is gone, the real one would count again.
    website = websites.build()
    header = f"{SESSION}=planted; {log_in(website)}"
    assert website.read_session(header) is None

    names = {cookie.name for cookie in website.make_logout_cookies(header)}

    assert names == {SESSION}


# Changing the key.


async def test_the_key_can_change_while_somebody_logs_in(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    before = oauth.WebLogin(client, key=OLD_KEY)
    between = oauth.WebLogin(client, key=[NEW_KEY, OLD_KEY])
    after = oauth.WebLogin(client, key=NEW_KEY)
    visitor = websites.Browser()
    early = discord.oauth.press(visitor.open(before, "/early"))
    late = discord.oauth.press(visitor.open(before, "/late"))
    new = discord.oauth.press(visitor.open(between, "/new"))
    assert len(visitor.cookies) == 3

    done = await between.finish(visitor.header, early)
    assert done.return_to == "/early"
    # Now the old key is gone.
    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await after.finish(visitor.header, late)
    done = await after.finish(visitor.header, new)
    assert done.return_to == "/new"


async def test_a_long_path_is_no_problem_while_the_key_changes(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    # Such a cookie is signed twice, the second time without the path.
    # Discord compares the code verifier, which comes from the same key.
    website = oauth.WebLogin(client, key=[NEW_KEY, OLD_KEY])
    visitor = websites.Browser()
    query = discord.oauth.press(visitor.open(website, f"/{'a' * 5000}"))

    done = await website.finish(visitor.header, query)

    assert done.user.id == 42
    assert done.return_to == "/"


def test_the_key_can_change_while_people_are_logged_in() -> None:
    before = websites.build(key=OLD_KEY)
    between = websites.build(key=[NEW_KEY, OLD_KEY])
    after = websites.build(key=(models.Secret(NEW_KEY),))
    old, new = log_in(before), log_in(between)

    assert between.read_session(old)
    assert between.read_session(new)
    assert after.read_session(new)
    assert after.read_session(old) is None
    assert before.read_session(new) is None


# Mistakes that appear before the first visitor.


@pytest.mark.parametrize("length", [1, 32, 39])
def test_a_short_key_is_refused(length: int) -> None:
    # Discord's client secrets have 32 characters. Who knows one must
    # not be able to log in as everybody.
    key = secrets.token_hex(length)[:length]

    for given in (key, models.Secret(key), [websites.KEY, key]):
        with pytest.raises(ValueError, match="needs 40 characters") as raised:
            websites.build(key=given)
        assert "secrets.token_urlsafe(32)" in str(raised.value)
        assert length == 1 or key not in str(raised.value)


@pytest.mark.parametrize("key", ["", [], (), [""], None, models.Secret("")])
def test_a_missing_key_is_refused(key: Any) -> None:
    # `os.environ.get` returns None if the variable is not there.
    with pytest.raises(ValueError, match=r"secrets\.token_urlsafe\(32\)"):
        websites.build(key=key)


def test_a_key_with_a_broken_byte_works() -> None:
    # Python reads such a byte in the environment like this.
    first, second = (
        websites.build(key=f"{'k' * 43}{sign}") for sign in "\udce4\udce5"
    )
    session = first.make_session_cookie(42)
    header = f"{session.name}={session.value}"

    assert first.read_session(header)
    assert second.read_session(header) is None


@pytest.mark.parametrize(
    "key", ["k" * 40, models.Secret("k" * 40), secrets.token_urlsafe(32)]
)
def test_a_long_key_is_fine(
    key: str | models.Secret | Sequence[str],
) -> None:
    website = websites.build(key=key)

    assert website.read_session(log_in(website))


def test_a_website_needs_an_address() -> None:
    with pytest.raises(ValueError, match="redirect_uri"):
        oauth.WebLogin(
            websites.make_client(redirect_uri=None), key=websites.KEY
        )
    with pytest.raises(ValueError, match="no address of a website"):
        websites.build("my-app://callback")


@pytest.mark.parametrize("seconds", [-1, 0, 0.5])
def test_a_session_lasts_a_second_or_more(seconds: float) -> None:
    lifetime = datetime.timedelta(seconds=seconds)

    with pytest.raises(ValueError, match="session_lifetime"):
        websites.build(lifetime=lifetime)


@pytest.mark.parametrize(
    "scopes", [[], ["email"], [models.OAuth2Scope.BOT], ["identify email"]]
)
def test_a_login_must_tell_who_it_is(scopes: list[str]) -> None:
    website = websites.build()

    with pytest.raises(ValueError, match=r"IDENTIFY|is no scope"):
        website.start(None, scopes=scopes)


# Cookies of another version, and requests with several headers.


@pytest.mark.parametrize(
    "content",
    [
        b"[]",
        b"[42]",
        b'["42",1]',
        b'[42,"yesterday"]',
        b"[42,-1]",
        b"[42,1e30]",
        b"[42,999999999999999]",
        b'{"user_id":42}',
        b"null",
        b"\xff",
        b"",
    ],
    ids=ascii,
)
async def test_a_cookie_of_another_version_counts_as_none(
    content: bytes,
) -> None:
    # Without a visitor who can do something about it, every page of the
    # website would fail for a week.
    website = websites.build()
    key = website._keys[0]
    header = websites.write(
        {
            name: key.sign(name, content)
            for name in (websites.SESSION, *websites.PLACES)
        }
    )

    assert website.read_session(header) is None
    assert website.start(header).cookies
    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(header, {"state": "x", "code": "y"})
    assert len(website.make_logout_cookies(header)) == 7


@pytest.mark.parametrize("seconds", [-(10**15), 10**15])
async def test_a_time_that_python_cannot_read_counts_as_none(
    seconds: int,
) -> None:
    # Everything else in these cookies is right.
    website = websites.build()
    key = website._keys[0]
    state = "x" * 43
    login = models.encode([state, seconds, "/", True])
    session = models.encode([42, seconds])
    signed = {name: key.sign(name, login) for name in websites.PLACES}
    signed[SESSION] = key.sign(SESSION, session)
    header = websites.write(signed)

    assert website.read_session(header) is None
    assert website.start(header).cookies
    with pytest.raises(errors.LoginError, match=websites.STARTED_ELSEWHERE):
        await website.finish(header, {"state": state, "code": "y"})


async def test_every_cookie_can_have_a_header_of_its_own() -> None:
    # HTTP/2 allows it, and some web servers do not join them.
    website, visitor = websites.build(), websites.Browser()
    visitor.take([website.make_session_cookie(42)])
    state = websites.read_state(visitor.open(website))
    headers = [
        "analytics=1",
        *(f"{name}={value}" for name, value in visitor.cookies.items()),
    ]

    session = website.read_session(headers)

    assert session is not None
    assert session.user_id == 42
    assert len(website.make_logout_cookies(headers)) == 2
    with pytest.raises(errors.LoginCancelledError):
        await website.finish(
            headers, {"state": state, "error": "access_denied"}
        )
    assert website.start(headers).cookies[0].name not in visitor.cookies


@pytest.mark.parametrize("scopes", [[], ["guilds"], ["email", "guilds"]])
def test_a_website_that_would_know_nobody_is_refused_at_once(
    scopes: list[str],
) -> None:
    client = oauth.OAuthClient(
        1234, "secret", redirect_uri=fake_oauth.REDIRECT, scopes=scopes
    )

    with pytest.raises(ValueError, match="nobody knows who it is"):
        oauth.WebLogin(client, key=websites.KEY)
