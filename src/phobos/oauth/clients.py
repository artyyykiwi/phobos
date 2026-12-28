"""The client for people who log in with Discord."""

from collections.abc import Collection, Mapping
import datetime
from typing import Final, override

from phobos import errors
from phobos import models
from phobos import permissions as permissions_lib
from phobos import restful
from phobos.oauth import attempts
from phobos.oauth import links
from phobos.oauth import stores

_URL: Final = "https://discord.com/api/v10"


class OAuthClient(restful.TokenClient):
    """Lets people log in, and makes calls for them.

    Open it with `async with`, once for your whole program:

        discord = oauth.OAuthClient(
            1234,
            os.environ["DISCORD_CLIENT_SECRET"],
            redirect_uri="https://example.com/callback",
        )

    For a website, give it to a `WebLogin`. If your website has its own
    sessions, or this is no website, `start_login` and `finish_login`
    are enough.
    """

    def __init__(
        self,
        client_id: int | str,
        client_secret: str | models.Secret | None = None,
        *,
        redirect_uri: str | None = None,
        scopes: Collection[models.OAuth2Scope | str] = (
            models.OAuth2Scope.IDENTIFY,
        ),
        is_public: bool = False,
        url: str = _URL,
    ) -> None:
        """Prepares everything, but does not connect.

        Args:
            client_id: The ID of your application.
            client_secret: Its secret, from the page OAuth2 on
                https://discord.com/developers/applications.
            redirect_uri: Where Discord sends people after the login. It
                must stand on the same page, letter by letter.
            scopes: What you ask people for, if a login does not say
                something else. Ask for little, because people read it.
            is_public: Whether this program has no secret, because it
                runs on the computers of other people. Then switch on
                `Public Client` on the same page.
            url: Where the API is. Only tests need another place.

        Raises:
            ValueError: One of these cannot work.
        """
        # Some tools print the variables of a function that failed.
        if isinstance(client_secret, str):
            client_secret = models.Secret(client_secret)
        if not f"{client_id}".isdecimal():
            client_id = ""  # It may be the secret, by mistake.
        super().__init__(
            client_id, client_secret, is_public=is_public, url=url
        )
        self.redirect_uri: str | None = (
            None
            if redirect_uri is None
            else links.check_redirect_uri(redirect_uri)
        )
        """Where Discord sends people after the login."""

        self.scopes: tuple[models.OAuth2Scope, ...] = links.check_scopes(
            scopes
        )
        """What a login asks for."""

        self._renewed = stores.Renewals(super().refresh_token)

    @override
    async def __aexit__(self, *_: object) -> None:
        """Waits for tokens that are being saved, and closes all."""
        try:
            await self._renewed.finish()
        finally:
            await super().__aexit__()

    @override
    async def refresh_token(
        self, token: models.AccessToken
    ) -> models.AccessToken:
        return await self._renewed.renew(token)

    @override
    async def revoke_token(self, token: models.AccessToken) -> None:
        # Discord says nothing if this one was renewed already, and then
        # the new one would go on.
        await super().revoke_token(await self._renewed.find_newest(token))

    @override
    def person(
        self,
        token: str
        | models.Secret
        | models.AccessToken
        | restful.TokenSource
        | stores.TokenStore,
    ) -> restful.PersonClient:
        """Returns a client that makes calls for one person.

        It works as long as this client is open, so it needs no
        `async with` of its own.

        Args:
            token: The token of the person. It works for a week. To make
                calls later too, give a `TokenStore`. Then the client
                renews the token in time and saves the new one.

        Raises:
            errors.SignatureError: A method of the store is wrong.
        """
        # Some tools print the variables of a function that failed.
        if isinstance(token, str):
            token = models.Secret(token)
        if isinstance(token, stores.TokenStore):
            return super().person(
                stores.Keeper(token, self._renewed, self.refresh_token)
            )
        return super().person(token)

    def start_login(
        self,
        *,
        scopes: Collection[models.OAuth2Scope | str] | None = None,
        prompt: links.Prompt = "none",
        permissions: permissions_lib.Permissions | None = None,
        guild_id: int | None = None,
        redirect_uri: str | None = None,
    ) -> attempts.LoginAttempt:
        """Starts a login. Send the person to its `url`.

        This needs no connection. Keep the attempt in the session of
        this visitor, on your server, for `finish_login`.

        Args:
            scopes: What to ask for, instead of the scopes of the
                client. With `BOT`, the person also chooses a server,
                and `AccessToken.guild` says which.
            prompt: `none` skips Discord's page for people who allowed
                the same before. `consent` always shows it, so that they
                can choose another account.
            permissions: What the bot may do in the server.
            guild_id: The server that is chosen already.
            redirect_uri: Another way back than that of the client.

        Raises:
            ValueError: Discord would refuse this login.
        """
        return self.prepare_login(
            attempts.make_secret(),
            attempts.make_secret(),
            scopes=scopes,
            prompt=prompt,
            permissions=permissions,
            guild_id=guild_id,
            redirect_uri=redirect_uri,
        )

    async def finish_login(
        self, attempt: attempts.LoginAttempt | None, query: Mapping[str, str]
    ) -> models.AccessToken:
        """Ends a login, when Discord sends the person back.

        Args:
            attempt: What `start_login` returned for this visitor. Take
                it out of their session first, because it is good for
                one try. None if there is none.
            query: What stands in the address after `?`.

        Raises:
            errors.LoginCancelledError: The person pressed Cancel.
            errors.LoginUnavailableError: Nobody can log in now.
            errors.LoginError: It did not work, or somebody tried a
                trick. You can show the text of all three to the person.
        """
        # Some tools print the variables of a function that failed.
        answer = attempts.Answer.read(query)
        del query
        if attempt is None:
            raise errors.LoginError(attempts.START_AGAIN)
        code = answer.check(attempt)
        try:
            return await self.exchange_code(
                code,
                redirect_uri=attempt.redirect_uri,
                code_verifier=attempt.code_verifier,
            )
        except attempts.PROBLEMS as error:
            raise attempts.explain(error) from error

    def prepare_login(
        self,
        state: models.Secret,
        code_verifier: models.Secret,
        *,
        scopes: Collection[models.OAuth2Scope | str] | None = None,
        prompt: links.Prompt = "none",
        permissions: permissions_lib.Permissions | None = None,
        guild_id: int | None = None,
        redirect_uri: str | None = None,
    ) -> attempts.LoginAttempt:
        """Starts a login with secrets that you made yourself.

        `start_login` makes new ones, and that is right for almost
        everybody.

        Args:
            state: At least 32 random bytes as text, new for each login.
            code_verifier: The same, but another one.
            scopes: As in `start_login`.
            prompt: As in `start_login`.
            permissions: As in `start_login`.
            guild_id: As in `start_login`.
            redirect_uri: As in `start_login`.

        Raises:
            ValueError: Discord would refuse this login, or somebody
                could guess a secret.
        """
        shortest = min(len(state.reveal()), len(code_verifier.reveal()))
        if shortest < attempts.SHORTEST:
            raise ValueError(
                f"Both secrets need {attempts.SHORTEST} characters or more. "
                "Make each with `secrets.token_urlsafe(32)`."
            )
        address = self.redirect_uri if redirect_uri is None else redirect_uri
        if address is None:
            raise ValueError(
                "A login needs a `redirect_uri`, the address where Discord "
                "sends the person. Give it to the OAuthClient."
            )
        names = self.scopes if scopes is None else links.check_scopes(scopes)
        if not names:
            raise ValueError(
                "A login needs a scope, such as models.OAuth2Scope.IDENTIFY."
            )
        # Discord documents that the two do not go together.
        has_verifier = links.NOT_WITH_PKCE not in names
        if self.is_public and not has_verifier:
            raise ValueError(
                f"A public client cannot ask for {links.NOT_WITH_PKCE.value}. "
                "Discord wants a client secret for it."
            )
        return attempts.LoginAttempt(
            url=links.authorize_url(
                self.client_id,
                scopes=names,
                redirect_uri=links.check_redirect_uri(address),
                state=state.reveal(),
                code_challenge=(
                    attempts.write_challenge(code_verifier)
                    if has_verifier
                    else None
                ),
                prompt=prompt,
                permissions=permissions,
                guild_id=guild_id,
            ),
            state=state,
            code_verifier=code_verifier if has_verifier else None,
            redirect_uri=address,
            started_at=datetime.datetime.now(datetime.UTC),
        )
