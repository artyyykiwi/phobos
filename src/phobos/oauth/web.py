"""The login of a website, without a database for it."""

from collections.abc import Collection, Mapping, Sequence
import datetime
import logging
import secrets
from typing import Annotated, Any, Final, NamedTuple, override
import urllib.parse

import msgspec

from phobos import errors
from phobos import models
from phobos import permissions as permissions_lib
from phobos import restful
from phobos.oauth import attempts
from phobos.oauth import clients
from phobos.oauth import cookies as cookies_lib
from phobos.oauth import links
from phobos.oauth import signing

_log = logging.getLogger(__name__)

_PLACES: Final = 6
"""How many logins one browser can have open, one for each tab.

Any page can start a login in somebody's browser. Many web servers
refuse a request with more than 8 KB of cookies, and the website needs
room for its own. So all logins together stay below 3.5 KB.
"""

_LONGEST_COOKIE: Final = 500

_Seconds = Annotated[int, msgspec.Meta(ge=0, le=253_402_300_799)]
"""A time as a number that Python can read, until the year 9999."""


class LoginStart(msgspec.Struct, frozen=True, kw_only=True):
    """What to answer to somebody who wants to log in."""

    url: str
    """Discord's page. Send the browser there, with the status 303."""

    cookies: tuple[cookies_lib.Cookie, ...]
    """Set all of them. They prove later that it is the same browser."""

    @override
    def __repr__(self) -> str:
        # The address has the state in it.
        return f"LoginStart(url='***', cookies={self.cookies!r})"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("url", "***"), ("cookies", self.cookies)]


class LoginResult(msgspec.Struct, frozen=True, kw_only=True):
    """Somebody has logged in."""

    user: models.User
    """Who it is."""

    token: models.AccessToken
    """What they allowed. Save it only if you need it later."""

    person: restful.PersonClient
    """Makes calls for them, such as `get_current_user_guilds`."""

    return_to: str
    """Where they wanted to go. It is always on your own website."""

    cookies: tuple[cookies_lib.Cookie, ...]
    """Set all of them. They clean up."""


class Session(msgspec.Struct, frozen=True, kw_only=True):
    """Somebody who has logged in before."""

    user_id: models.Snowflake
    started_at: datetime.datetime
    """When. To log somebody out everywhere, keep a time for each
    person, and refuse sessions that are older.
    """


class _Waiting(msgspec.Struct, frozen=True, kw_only=True, array_like=True):
    """What the cookie of a login says."""

    state: models.Secret
    started_at: _Seconds
    return_to: str
    has_verifier: bool


class _Visit(msgspec.Struct, frozen=True, kw_only=True, array_like=True):
    """What the cookie of a session says."""

    user_id: int
    started_at: _Seconds


class _Place(NamedTuple):
    """A login that waits in the browser of a visitor."""

    name: str
    """The name of its cookie."""

    waiting: _Waiting
    key: signing.Key
    """What signed it."""


class WebLogin:
    """Logs people in on a website, with any web framework.

    It takes the header `Cookie` of a request and gives back cookies and
    an address. Everything about a login that waits is in the browser of
    the visitor, signed, so it still works after a restart and with
    several servers.

    The website needs HTTPS. Only http://localhost works without it, to
    try things out.
    """

    def __init__(
        self,
        client: clients.OAuthClient,
        *,
        key: str | models.Secret | Sequence[str | models.Secret],
        session_lifetime: datetime.timedelta = datetime.timedelta(days=7),
    ) -> None:
        """Prepares everything.

        Args:
            client: The client with your application. It needs a
                `redirect_uri` and the scope `IDENTIFY`.
            key: Signs the cookies. Who has it can log in as everybody,
                so keep it like a password. To change it, give the new
                one and then the old one, until all sessions have ended.
            session_lifetime: How long somebody stays logged in.

        Raises:
            ValueError: One of these cannot work.
        """
        # Some tools print the variables of a function that failed.
        key = signing.hide_keys(key)
        _check_scopes(client.scopes)
        if client.redirect_uri is None:
            raise ValueError(
                "A website needs an OAuthClient with a `redirect_uri`, such "
                "as https://example.com/callback."
            )
        split = urllib.parse.urlsplit(client.redirect_uri)
        if split.scheme not in {"http", "https"}:
            raise ValueError(
                f"{client.redirect_uri!r} is no address of a website. It "
                "starts with https://."
            )
        if session_lifetime < datetime.timedelta(seconds=1):
            raise ValueError("`session_lifetime` must be a second or more.")
        self._client = client
        self._redirect_uri = client.redirect_uri
        self._keys = signing.read_keys(
            key,
            place=f"{client.client_id} at {split.scheme}://{split.netloc}",
        )
        self._lifetime = session_lifetime
        self._is_secure = split.scheme == "https"
        # Only the website itself can set a cookie with this name, and
        # none of its neighbours. Browsers want HTTPS for that.
        prefix = "__Host-" if self._is_secure else ""
        self._session = f"{prefix}phobos-session"
        self._places = tuple(
            f"{prefix}phobos-login-{number}" for number in range(_PLACES)
        )

    def start(
        self,
        cookie_header: str | Sequence[str] | None,
        *,
        return_to: str | None = "/",
        scopes: Collection[models.OAuth2Scope | str] | None = None,
        prompt: links.Prompt = "none",
        permissions: permissions_lib.Permissions | None = None,
        guild_id: int | None = None,
    ) -> LoginStart:
        """Starts a login. This does not connect.

        Args:
            cookie_header: The header `Cookie` of the request. With
                HTTP/2 there can be several, so take all of them, such
                as `request.headers.getlist("cookie")`.
            return_to: Where the person goes after the login, such as
                `/settings`. An address that could lead away from your
                website, or a very long one, becomes `/`. So it may come
                from a visitor.
            scopes: What to ask for, instead of the client's scopes.
                `IDENTIFY` must be one of them, or nobody knows who it
                is.
            prompt: `none` skips Discord's page for people who allowed
                the same before. `consent` always shows it. Use that to
                connect an account that exists already, so that the
                person sees which Discord account it will be.
            permissions: With the scope `BOT`, what the bot may do in
                the server.
            guild_id: With the scope `BOT`, the server that is chosen
                already.

        Raises:
            ValueError: Discord would refuse these scopes.
        """
        # Some tools print the variables of a function that failed.
        sent = cookies_lib.read(cookie_header)
        del cookie_header
        if scopes is not None:
            scopes = links.check_scopes(scopes)
            _check_scopes(scopes)
        state = attempts.make_secret()
        attempt = self._client.prepare_login(
            state,
            self._keys[0].make_verifier(state),
            scopes=scopes,
            prompt=prompt,
            permissions=permissions,
            guild_id=guild_id,
        )
        if return_to is None or not links.is_safe_path(return_to):
            return_to = "/"
        waiting = _Waiting(
            state=state,
            started_at=int(attempt.started_at.timestamp()),
            return_to=return_to,
            has_verifier=attempt.code_verifier is not None,
        )
        place = self._choose_place(sent)
        value = self._keys[0].sign(place, models.encode(waiting))
        if len(value) > _LONGEST_COOKIE:
            waiting = msgspec.structs.replace(waiting, return_to="/")
            value = self._keys[0].sign(place, models.encode(waiting))
        cookie = cookies_lib.write(
            place,
            value,
            lifetime=attempts.LONGEST,
            is_secure=self._is_secure,
        )
        return LoginStart(url=attempt.url, cookies=(cookie,))

    async def finish(
        self,
        cookie_header: str | Sequence[str] | None,
        query: Mapping[str, str],
    ) -> LoginResult:
        """Ends a login, when Discord sends the person back.

        Args:
            cookie_header: The header `Cookie` of the request.
            query: What stands in the address after `?`, as your web
                framework gives it.

        Raises:
            errors.LoginCancelledError: The person pressed Cancel.
            errors.LoginUnavailableError: Nobody can log in now.
            errors.LoginError: It did not work, or somebody tried a
                trick. You can show the text of all three to the person.
        """
        # Some tools print the variables of a function that failed.
        sent = cookies_lib.read(cookie_header)
        answer = attempts.Answer.read(query)
        del cookie_header, query
        waiting_logins = self._find_logins(sent)
        same = [
            place
            for place in waiting_logins
            if attempts.is_same(place.waiting.state, answer.state)
        ]
        if not same:
            _log.info(
                "Somebody came back from Discord without their own login. "
                "Cookies of logins: %d, and %d are good.",
                sum(name in sent for name in self._places),
                len(waiting_logins),
            )
            raise errors.LoginError(attempts.START_AGAIN)
        name, waiting, key = same[0]
        attempt = attempts.LoginAttempt(
            url="",
            state=waiting.state,
            code_verifier=(
                key.make_verifier(waiting.state)
                if waiting.has_verifier
                else None
            ),
            redirect_uri=self._redirect_uri,
            started_at=_read_time(waiting.started_at),
        )
        code = answer.check(attempt)
        try:
            token = await self._client.exchange_code(
                code,
                redirect_uri=attempt.redirect_uri,
                code_verifier=attempt.code_verifier,
            )
            person = self._client.person(token)
            user = await person.get_current_user()
        except attempts.PROBLEMS as error:
            raise attempts.explain(error) from error
        return LoginResult(
            user=user,
            token=token,
            person=person,
            return_to=waiting.return_to,
            cookies=(cookies_lib.delete(name, is_secure=self._is_secure),),
        )

    def make_session_cookie(self, user_id: int) -> cookies_lib.Cookie:
        """Makes the cookie that keeps somebody logged in.

        The person can read it, but not change it. It says only who they
        are and since when.

        Args:
            user_id: The person. Take it from `LoginResult.user`, and
                never from the request.
        """
        now = int(datetime.datetime.now(datetime.UTC).timestamp())
        visit = _Visit(user_id=int(user_id), started_at=now)
        return cookies_lib.write(
            self._session,
            self._keys[0].sign(self._session, models.encode(visit)),
            lifetime=self._lifetime,
            is_secure=self._is_secure,
        )

    def read_session(
        self, cookie_header: str | Sequence[str] | None
    ) -> Session | None:
        """Says who sends a request.

        Args:
            cookie_header: The header `Cookie` of the request.

        Returns:
            None if nobody is logged in.
        """
        value = cookies_lib.read(cookie_header).get(self._session)
        found = self._read_cookie(self._session, value, _Visit)
        if found is None:
            return None
        visit, _ = found
        if _is_over(visit.started_at, self._lifetime):
            return None
        return Session(
            user_id=models.Snowflake(visit.user_id),
            started_at=_read_time(visit.started_at),
        )

    def make_logout_cookies(
        self, cookie_header: str | Sequence[str] | None
    ) -> tuple[cookies_lib.Cookie, ...]:
        """Makes the cookies that log somebody out in this browser.

        Do this only for a `POST`. Another website can send one too, but
        then the browser leaves out the cookies, and nothing happens.

        The person keeps the app in their settings of Discord.
        `revoke_token` removes it there.

        Args:
            cookie_header: The header `Cookie` of the request.
        """
        sent = cookies_lib.read_names(cookie_header)
        return tuple(
            cookies_lib.delete(name, is_secure=self._is_secure)
            # A login that still waits belongs to the same person.
            for name in (self._session, *self._places)
            if name in sent
        )

    def _read_cookie[Kind](
        self, name: str, value: models.Secret | None, kind: type[Kind]
    ) -> tuple[Kind, signing.Key] | None:
        """Reads what this website signed, and finds the key for it."""
        if value is None:
            return None
        for key in self._keys:
            content = key.read(name, value)
            if content is not None:
                try:
                    return models.decode(content, kind), key
                except errors.DecodeError:
                    return None  # Another version of Phobos wrote it.
        return None

    def _find_logins(self, sent: Mapping[str, models.Secret]) -> list[_Place]:
        """Finds the logins that wait in this browser, oldest first."""
        found: list[_Place] = []
        for name in self._places:
            login = self._read_cookie(name, sent.get(name), _Waiting)
            if login is None:
                continue
            waiting, key = login
            if not _is_over(waiting.started_at, attempts.LONGEST):
                found.append(_Place(name, waiting, key))
        return sorted(found, key=lambda place: place.waiting.started_at)

    def _choose_place(self, sent: Mapping[str, models.Secret]) -> str:
        """Finds the name of the cookie for a new login.

        A browser that opens several tabs at once sends the same cookies
        for each. So the place is chosen by chance.
        """
        waiting = [place.name for place in self._find_logins(sent)]
        free = [name for name in self._places if name not in waiting]
        return secrets.choice(free) if free else waiting[0]


def _read_time(seconds: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(seconds, datetime.UTC)


def _is_over(started_at: int, lifetime: datetime.timedelta) -> bool:
    age = datetime.datetime.now(datetime.UTC) - _read_time(started_at)
    return age > lifetime


def _check_scopes(scopes: Collection[models.OAuth2Scope]) -> None:
    if models.OAuth2Scope.IDENTIFY not in scopes:
        raise ValueError(
            "The login of a website needs models.OAuth2Scope.IDENTIFY, or "
            "nobody knows who it is."
        )
