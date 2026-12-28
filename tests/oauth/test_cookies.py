"""Cookies are read exactly, and nobody can change or move one."""

from http import cookies as http_cookies
import string
import types
from typing import Any

from aiohttp import web
import pytest

from oauth import websites
from phobos import errors
from phobos import models
from phobos import oauth
from phobos.oauth import cookies
from phobos.oauth import signing

SESSION = websites.SESSION
LOCAL = [
    "http://localhost:8080/callback",
    "http://127.0.0.1:8080/callback",
    "http://[::1]:8080/callback",
]


async def accepts(website: oauth.WebLogin, header: str, state: str) -> bool:
    """Whether a website knows this login.

    Somebody who pressed Cancel is told so only after that, and it needs
    no connection.
    """
    try:
        await website.finish(
            header, {"state": state, "error": "access_denied"}
        )
    except errors.LoginCancelledError:
        return True
    except errors.LoginError:
        return False
    raise AssertionError("Nobody can log in without a code.")


def read(header: str | list[str] | None) -> dict[str, str]:
    """Reads a header, and shows the values."""
    return {
        name: value.reveal() for name, value in cookies.read(header).items()
    }


# Reading the header.


@pytest.mark.parametrize(
    ("header", "found"),
    [
        (None, {}),
        ("a=1", {"a": "1"}),
        ("a=1; b=2", {"a": "1", "b": "2"}),
        ("a=1;b=2", {"a": "1", "b": "2"}),
        ("  a=1 ;\tb=2\t", {"a": "1", "b": "2"}),
        ("a=1=2==", {"a": "1=2=="}),
        ('a="1"', {"a": '"1"'}),
        ("a=%41+b", {"a": "%41+b"}),
        ("a=", {"a": ""}),
        ("a", {"a": ""}),
        ("A=1; a=2", {"A": "1", "a": "2"}),
        # With HTTP/2, a browser may send each cookie for itself.
        ([], {}),
        (["a=1"], {"a": "1"}),
        (["a=1", "b=2; c=3"], {"a": "1", "b": "2", "c": "3"}),
        (["a=1", "a=2", "b=3"], {"b": "3"}),
    ],
)
def test_the_header_is_read(
    header: str | list[str] | None, found: dict[str, str]
) -> None:
    assert read(header) == found


@pytest.mark.parametrize("header", ["", " ", ";", "; ;", "=x", ";;a=1;;"])
def test_a_header_without_names_is_no_problem(header: str) -> None:
    found = read(header)

    assert not {*found} - {"", "a"}
    assert found.get("a", "1") == "1"


@pytest.mark.parametrize(
    "header", ["a=1; b=2; a=3", "a=1; b=2; a=1", "a=1; a; b=2; a=1", "a;a;b=2"]
)
def test_a_name_that_is_there_twice_counts_as_missing(header: str) -> None:
    assert read(header) == {"b": "2"}


@pytest.mark.parametrize(
    "space", ["\u2000", "\xa0", "\u3000", "\ufeff", "\x0b", "\x1c", "\x85"]
)
def test_an_odd_space_belongs_to_the_name(space: str) -> None:
    # Web frameworks cut some of these off. A browser does not, so there
    # another website below the same domain may set such a cookie.
    header = f"{space}{SESSION}=planted; {SESSION}{space}=planted"

    assert SESSION not in read(header)
    assert read(f"{header}; {SESSION}=real")[SESSION] == "real"


@pytest.mark.parametrize(
    "wrong",
    [
        {},
        {"a": "1"},
        http_cookies.SimpleCookie("a=1"),
        types.MappingProxyType({"a": "1"}),
        {"a=1"},
        b"a=1",
        [b"a=1"],
        [("a", "1")],
    ],
    ids=lambda wrong: type(wrong).__name__,
)
async def test_what_a_framework_has_read_is_a_mistake(wrong: Any) -> None:
    website = websites.build()
    sentence = r'request\.headers\.get\("Cookie"\)'

    with pytest.raises(ValueError, match=sentence):
        website.start(wrong)
    with pytest.raises(ValueError, match=sentence):
        await website.finish(wrong, {})
    with pytest.raises(ValueError, match=sentence):
        website.read_session(wrong)
    with pytest.raises(ValueError, match=sentence):
        website.make_logout_cookies(wrong)


# What the browser gets.


def test_with_https_only_the_website_itself_can_set_them() -> None:
    website = websites.build()
    session = website.make_session_cookie(42)
    login = website.start(None).cookies[0]
    deleted = website.make_logout_cookies(websites.write({SESSION: "x"}))[0]

    rules = {"path": "/", "secure": True, "httponly": True, "samesite": "lax"}
    assert session.name == deleted.name == SESSION
    assert login.name.startswith(websites.LOGIN)
    assert session.attributes == {**rules, "max_age": 7 * 24 * 60 * 60}
    assert login.attributes == {**rules, "max_age": 10 * 60}
    assert deleted.attributes == {**rules, "max_age": 0}
    assert deleted.value == ""


@pytest.mark.parametrize("callback", LOCAL)
def test_without_https_they_have_plain_names(callback: str) -> None:
    # Safari forgets the others there.
    website = websites.build(callback)
    session = website.make_session_cookie(42)
    login = website.start(None).cookies[0]
    deleted = website.make_logout_cookies("phobos-session=x")[0]

    assert session.name == deleted.name == "phobos-session"
    assert login.name.startswith("phobos-login-")
    for cookie in (session, login, deleted):
        assert cookie.attributes["secure"] is False
        assert cookie.attributes["httponly"] is True
        assert cookie.attributes["samesite"] == "lax"
        assert cookie.attributes["path"] == "/"


def test_a_web_framework_takes_the_attributes_as_they_are() -> None:
    website = websites.build()
    session = website.make_session_cookie(42)
    deleted = website.make_logout_cookies(f"{SESSION}=x")[0]
    response = web.Response()

    for cookie in (session, deleted):
        response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
        written = response.cookies[cookie.name].OutputString().split("; ")
        assert written[0] == f"{SESSION}={cookie.value or '""'}"
        assert {rule.lower() for rule in written[1:]} == {
            "httponly",
            f"max-age={cookie.attributes['max_age']}",
            "path=/",
            "samesite=lax",
            "secure",
        }


def test_a_cookie_does_not_show_its_value() -> None:
    website = websites.build()
    cookie = website.make_session_cookie(42)
    begun = website.start(None)

    assert SESSION in repr(cookie)
    assert cookie.value not in repr(cookie)
    assert websites.read_state(begun.url) not in repr(begun)
    assert begun.cookies[0].value not in repr(begun)


# Changed, cut and copied cookies.


def test_one_changed_character_ends_a_session() -> None:
    website = websites.build()
    value = website.make_session_cookie(42).value
    assert website.read_session(f"{SESSION}={value}")

    for place, sign in enumerate(value):
        other = "A" if sign != "A" else "B"
        changed = value[:place] + other + value[place + 1 :]
        assert website.read_session(f"{SESSION}={changed}") is None


def test_a_signature_can_be_written_in_only_one_way() -> None:
    # The last character has two bits that Base64 does not need.
    website = websites.build()
    value = website.make_session_cookie(42).value

    others = {*string.ascii_letters, *string.digits, *"-_=."} - {value[-1]}
    for sign in others:
        changed = f"{SESSION}={value[:-1]}{sign}"
        assert website.read_session(changed) is None


def test_a_part_of_a_cookie_is_worth_nothing() -> None:
    website = websites.build()
    value = website.make_session_cookie(42).value
    text, signature = value.split(".")

    pieces = [value[:end] for end in range(len(value))]
    pieces += [value[start:] for start in range(1, len(value))]
    pieces += [
        f"{signature}.{text}",
        f"{text}.{text}",
        f"{value}.",
        f".{value}",
    ]
    pieces += [f"{value}=", f"{text}=.{signature}", f'"{value}"', value * 2]
    pieces += [f"{value}\udc80", "é.é", "\ud800", "0" * 9_000]
    for piece in pieces:
        assert website.read_session(f"{SESSION}={piece}") is None


@pytest.mark.parametrize(
    "stranger",
    [
        websites.build(key="o" * 43),
        websites.build("https://other.example.com/callback"),
        websites.build("https://example.com:8443/callback"),
        websites.build(application=5678),
    ],
    ids=["key", "website", "port", "application"],
)
async def test_a_cookie_from_elsewhere_is_worth_nothing(
    stranger: oauth.WebLogin,
) -> None:
    website, visitor = websites.build(), websites.Browser()
    visitor.take([stranger.make_session_cookie(42)])
    state = websites.read_state(visitor.open(stranger))
    header = websites.write(visitor.cookies)

    assert stranger.read_session(header)
    assert await accepts(stranger, header, state)
    assert website.read_session(header) is None
    assert not await accepts(website, header, state)


async def test_a_cookie_without_https_is_worth_nothing_with_it() -> None:
    website, stranger = (
        websites.build("https://localhost/callback"),
        websites.build("http://localhost/callback"),
    )
    begun = stranger.start(None)
    value = stranger.make_session_cookie(42).value
    place = begun.cookies[0].name
    header = websites.write(
        {SESSION: value, f"__Host-{place}": begun.cookies[0].value}
    )

    assert stranger.read_session(f"phobos-session={value}")
    assert website.read_session(header) is None
    assert not await accepts(website, header, websites.read_state(begun.url))


def test_a_login_is_no_session() -> None:
    website = websites.build()
    begun = website.start(None)

    assert website.read_session(f"{SESSION}={begun.cookies[0].value}") is None


async def test_a_session_is_no_login() -> None:
    website = websites.build()
    value = website.make_session_cookie(42).value
    header = websites.write(dict.fromkeys(websites.PLACES, value))

    for state in ("", "42", value):
        assert not await accepts(website, header, state)
    assert website.start(header).cookies


async def test_a_login_stays_in_its_place() -> None:
    website = websites.build()
    begun = website.start(None)
    (cookie,) = begun.cookies
    state = websites.read_state(begun.url)

    assert await accepts(website, f"{cookie.name}={cookie.value}", state)
    for other in {*websites.PLACES} - {cookie.name}:
        assert not await accepts(website, f"{other}={cookie.value}", state)


async def test_a_doubled_cookie_is_worth_nothing() -> None:
    # Somebody has planted one of them, and nobody knows which.
    website = websites.build()
    session = website.make_session_cookie(42).value
    begun = website.start(None)
    (login,) = begun.cookies
    state = websites.read_state(begun.url)

    twice = f"{SESSION}={session}; {SESSION}=x"
    assert website.read_session(twice) is None
    assert not await accepts(
        website, f"{login.name}=x; {login.name}={login.value}", state
    )


# The code verifier, which stands in no cookie.


def test_only_the_website_can_make_a_code_verifier() -> None:
    # The state is in the cookie and in the address. Who has seen it
    # must not know the verifier too.
    state = models.Secret("s" * 43)
    website, stranger = (
        signing.Key(models.Secret(sign * 43), place="here") for sign in "kn"
    )

    assert website.make_verifier(state) != stranger.make_verifier(state)


def test_a_code_verifier_is_never_the_signature_of_a_cookie() -> None:
    # A visitor sees many signatures. None may help to end a login.
    key = signing.Key(models.Secret("k" * 43), place="here")
    text, _, signature = key.sign(SESSION, b"content").partition(".")

    verifier = key.make_verifier(models.Secret(f"{SESSION}={text}"))

    assert verifier.reveal() != signature
