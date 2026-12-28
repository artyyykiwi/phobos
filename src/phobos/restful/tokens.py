"""The calls that get, renew and end the tokens of people."""

import base64
from collections.abc import Iterable, Mapping
import datetime
from typing import Final, Self
import urllib.parse

from phobos import errors
from phobos import models
from phobos.restful import base
from phobos.restful import calls
from phobos.restful import people
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads

_NO_SECRET: Final = (
    "The client secret is missing. It is on the page OAuth2 of your "
    "application on https://discord.com/developers/applications. If your "
    "program runs on the computers of other people, it must not have one. "
    "Then write `is_public=True`."
)

_REST: Final = 60.0
"""How many seconds not to ask after Discord refused the client secret.

Visitors would go on, and Discord blocks an address after 10,000 such
answers in 10 minutes. A bot on the same computer would be blocked too.
"""


class TokenClient:
    """Gets the tokens that let a program act for a person.

    Open it with `async with`. It makes only the calls of OAuth2.
    `oauth.OAuthClient` does the rest of a login too, such as the link
    to Discord's page.

    A call that may have reached Discord is not tried again, because
    every code and every token to renew works only once. Only
    `revoke_token` may be repeated.
    """

    def __init__(
        self,
        client_id: int | str,
        client_secret: str | models.Secret | None = None,
        *,
        is_public: bool = False,
        url: str = base.URL,
    ) -> None:
        """Prepares everything, but does not connect.

        Args:
            client_id: The ID of your application.
            client_secret: Its secret, from the page OAuth2 on
                https://discord.com/developers/applications.
            is_public: Whether this program has no secret, because it
                runs on the computers of other people. Then switch on
                `Public Client` on the same page.
            url: Where the API is. Only tests need another place.

        Raises:
            ValueError: This cannot be the ID or the secret, or the
                secret is missing.
        """
        # Some tools print the variables of a function that failed.
        if isinstance(client_secret, str):
            client_secret = models.Secret(client_secret)
        if not f"{client_id}".isdecimal():
            client_id = ""  # It may be the secret, by mistake.
        self.client_id: int = _read_client_id(client_id)
        """The ID of the application."""

        self._connections = transport.Connections(keeps_cookies=False)
        self._crowd = people.Crowd(url.rstrip("/"), self._connections)
        if is_public != (client_secret is None):
            raise ValueError(
                "A public client has no secret. Leave out one of the two."
                if is_public
                else _NO_SECRET
            )
        self.is_public: bool = is_public
        """Whether this program has no secret."""

        # Strangers can fill the line of the logins with wrong codes.
        # Those whose token has to be renewed have a line of their own.
        self._logins, self._renewals = (
            transport.Transport(
                url.rstrip("/"),
                authorization=None
                if client_secret is None
                else _write_basic(self.client_id, client_secret),
                shared=self._connections,
                longest_wait=people.LONGEST_WAIT,
            )
            for _ in range(2)
        )

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        await self._connections.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection."""
        await self._connections.close()

    def person(
        self,
        token: str | models.Secret | models.AccessToken | people.TokenSource,
    ) -> people.PersonClient:
        """Returns a client that makes calls for one person.

        It works as long as this client is open, so it needs no
        `async with` of its own.

        Args:
            token: The token of the person, or something that knows it.
        """
        # Some tools print the variables of a function that failed.
        if isinstance(token, str):
            token = models.Secret(token)
        return people.PersonClient(token, crowd=self._crowd)

    async def exchange_code(
        self,
        code: str | models.Secret,
        *,
        redirect_uri: str | None = None,
        code_verifier: str | models.Secret | None = None,
    ) -> models.AccessToken:
        """Gets the token for a code from Discord's page.

        Args:
            code: What Discord put into the address of the visitor.
            redirect_uri: The same as in the link to Discord's page. An
                activity has none.
            code_verifier: The secret behind the `code_challenge` of the
                link, if it had one.

        Raises:
            errors.OAuthError: Discord refused, for example because
                somebody has used the code before.
            errors.HTTPError: Discord has another problem.
            errors.UnreachableError: The connection failed.
        """
        # Some tools print the variables of a function that failed.
        if isinstance(code, str):
            code = models.Secret(code)
        if isinstance(code_verifier, str):
            code_verifier = models.Secret(code_verifier)
        form: dict[str, str | models.Secret] = {"code": code}
        if redirect_uri is not None:
            form["redirect_uri"] = redirect_uri
        if code_verifier is not None:
            form["code_verifier"] = code_verifier
        return await self._get_token("authorization_code", form)

    async def refresh_token(
        self, token: models.AccessToken
    ) -> models.AccessToken:
        """Gets a new token before or after the old one has ended.

        Save the answer at once. The old one is dead now, and without
        the new one, the person has to log in again.

        Args:
            token: The old token. The new one keeps its `webhook` and
                its `guild`, which Discord sends only once.

        Raises:
            ValueError: The token has no `refresh_token`.
            errors.LoginNeededError: Discord accepts it no longer.
            errors.OAuthError: Discord refused for another reason.
            errors.HTTPError: Discord has another problem.
            errors.UnreachableError: The connection failed.
        """
        if token.refresh_token is None:
            raise ValueError(
                "This token has no `refresh_token`, so nobody can renew it. "
                "The person has to log in again."
            )
        try:
            fresh = await self._get_token(
                "refresh_token", {"refresh_token": token.refresh_token}
            )
        except errors.OAuthError as error:
            if error.error != "invalid_grant":
                raise
            raise errors.LoginNeededError(
                "POST /oauth2/token",
                status=error.status,
                code=error.code,
                text=error.text,
            ) from None
        return models.replace(
            fresh,
            # Without a new one, the old one stays good.
            refresh_token=fresh.refresh_token or token.refresh_token,
            guild=fresh.guild or token.guild,
            webhook=fresh.webhook or token.webhook,
        )

    async def get_client_credentials_token(
        self, scopes: Iterable[models.OAuth2Scope | str]
    ) -> models.AccessToken:
        """Gets a token for the person who owns the application.

        That is you, and never a visitor. It is good for tests, and to
        change commands without a bot. If the application belongs to a
        team, only `IDENTIFY` and `APPLICATIONS_COMMANDS_UPDATE` work.

        Args:
            scopes: What the token is for.

        Raises:
            ValueError: This client has no secret, or the scopes are one
                text and no list.
            errors.OAuthError: Discord refused.
            errors.HTTPError: Discord has another problem.
            errors.UnreachableError: The connection failed.
        """
        if self.is_public:
            raise ValueError(
                "A public client cannot do this without a secret."
            )
        if isinstance(scopes, str):
            raise ValueError(
                "The scopes are a list, such as "
                "[models.OAuth2Scope.IDENTIFY]. This is one text."
            )
        return await self._get_token(
            "client_credentials", {"scope": " ".join(scopes)}
        )

    async def revoke_token(self, token: models.AccessToken) -> None:
        """Ends everything that a person has allowed.

        All their tokens for this application end, also those on other
        devices. So do not call this when somebody only logs out.

        Args:
            token: A token of the person.

        Raises:
            errors.OAuthError: Discord refused.
            errors.HTTPError: Discord has another problem.
            errors.UnreachableError: The connection failed.
        """
        # A second time changes nothing, so it may be tried again.
        await self._send(
            "/oauth2/token/revoke",
            # The access token may have ended already, but not this one.
            {"token": token.refresh_token or token.access_token},
            again=True,
        )

    async def _get_token(
        self, kind: str, form: Mapping[str, str | models.Secret]
    ) -> models.AccessToken:
        # The time before the call, so the token never seems to last
        # longer than it does.
        now = datetime.datetime.now(datetime.UTC)
        raw = await self._send("/oauth2/token", {"grant_type": kind, **form})
        try:
            token = models.decode(raw, models.AccessToken)
        except errors.DecodeError:
            # Some tools print the variables of a function that failed.
            del raw
            raise
        if token.expires_at is None and token.expires_in is not None:
            seconds = datetime.timedelta(seconds=token.expires_in)
            token = models.replace(token, expires_at=now + seconds)
        return token

    async def _send(
        self,
        path: str,
        form: Mapping[str, str | models.Secret],
        *,
        again: bool = False,
    ) -> bytes:
        # With a secret, the header names the application already.
        name = {"client_id": f"{self.client_id}"} if self.is_public else {}
        is_renewal = "refresh_token" in form
        caller = self._renewals if is_renewal else self._logins
        try:
            return await caller.call(
                calls.Call(
                    route=routes.Route("POST", path),
                    body=uploads.Body(form={**name, **form}),
                    is_idempotent=again,
                )
            )
        except errors.OAuthError as error:
            if error.error == "invalid_client":
                self._logins.stop(error, seconds=_REST)
                self._renewals.stop(error, seconds=_REST)
            raise


def _read_client_id(client_id: int | str) -> int:
    """Reads the ID, also from the environment, where it is text."""
    text = str(client_id)
    if not text.isdecimal():
        raise ValueError(
            "The client ID is a number, and this is none. It is on the page "
            "OAuth2 of your application on "
            "https://discord.com/developers/applications."
        )
    return int(text)


def _write_basic(client_id: int, secret: models.Secret) -> models.Secret:
    """Writes who the application is, as RFC 6749 wants it.

    Raises:
        ValueError: This cannot be a client secret.
    """
    text = secret.reveal()
    if not text:
        raise ValueError(_NO_SECRET)
    if not text.isprintable() or " " in text:
        del secret, text
        raise ValueError(
            "The client secret has a space or a line break in it. Copy it "
            "again from the page OAuth2 of your application on "
            "https://discord.com/developers/applications."
        )
    pair = f"{client_id:d}:{urllib.parse.quote_plus(text)}".encode()
    return transport.authorize(
        "Basic", models.Secret(base64.b64encode(pair).decode())
    )
