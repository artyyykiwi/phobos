"""A website, the browsers of its visitors, and a clock for both."""

from collections.abc import Iterable, Mapping, Sequence
import datetime
from typing import Self, override
import urllib.parse

from fake_discord import oauth as fake_oauth
from phobos import models
from phobos import oauth

KEY = "k" * 43
SESSION = "__Host-phobos-session"
LOGIN = "__Host-phobos-login-"
"""Where the name of a cookie for a login starts. A number follows."""

PLACES = [f"{LOGIN}{number}" for number in range(6)]

STARTED_ELSEWHERE = "did not start in this browser"
USED = "is over or was used before"

_LONGEST = 4096
"""A browser forgets a longer cookie, and tells nobody."""


class Browser:
    """Somebody who visits the website."""

    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    @property
    def header(self) -> str | None:
        """What stands in the header `Cookie` of the next request."""
        return write(self.cookies) if self.cookies else None

    def take(self, cookies: Iterable[oauth.Cookie]) -> None:
        """Keeps new cookies, as a real browser does."""
        for cookie in cookies:
            rules = cookie.attributes
            assert len(cookie.name) + len(cookie.value) <= _LONGEST
            if cookie.name.startswith("__Host-"):
                # Without these, a real one would forget the cookie.
                assert rules["secure"]
                assert rules["path"] == "/"
            if rules["max_age"] > 0:
                self.cookies[cookie.name] = cookie.value
            else:
                self.cookies.pop(cookie.name, None)

    def open(
        self, website: oauth.WebLogin, return_to: str | None = "/"
    ) -> str:
        """Opens the page for the login and returns Discord's address."""
        begun = website.start(self.header, return_to=return_to)
        self.take(begun.cookies)
        return begun.url


class Clock(datetime.datetime):
    """Takes the place of `datetime.datetime`, and stands still."""

    passed = datetime.timedelta()

    @override
    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 12, 28, 12, tzinfo=tz) + cls.passed

    @classmethod
    def move(cls, **time: float) -> None:
        """Lets time pass, such as `minutes=10`."""
        cls.passed += datetime.timedelta(**time)


def write(cookies: Mapping[str, str]) -> str:
    """Writes the header `Cookie`."""
    return "; ".join(f"{name}={value}" for name, value in cookies.items())


def read_state(url: str) -> str:
    """Returns the state in the address of Discord's page."""
    query = urllib.parse.urlsplit(url).query
    return urllib.parse.parse_qs(query)["state"][0]


def make_client(
    url: str = "http://127.0.0.1:9",
    *,
    redirect_uri: str | None = fake_oauth.REDIRECT,
    application: int = fake_oauth.CLIENT_ID,
) -> oauth.OAuthClient:
    """Makes a client. Without a `url`, it cannot reach anybody."""
    return oauth.OAuthClient(
        application, fake_oauth.SECRET, redirect_uri=redirect_uri, url=url
    )


def build(
    redirect_uri: str = fake_oauth.REDIRECT,
    *,
    key: str | models.Secret | Sequence[str | models.Secret] = KEY,
    application: int = fake_oauth.CLIENT_ID,
    lifetime: datetime.timedelta = datetime.timedelta(days=7),
) -> oauth.WebLogin:
    """Makes the login of a website that never connects."""
    client = make_client(redirect_uri=redirect_uri, application=application)
    return oauth.WebLogin(client, key=key, session_lifetime=lifetime)
