"""The calls that a program makes for a person, with their token."""

from collections.abc import Mapping, Sequence
import datetime
import time
from typing import Final, Protocol, Self, override, runtime_checkable

import msgspec

from phobos import callables
from phobos import errors
from phobos import models
from phobos.restful import base
from phobos.restful import calls
from phobos.restful import responses
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import values

LONGEST_WAIT: Final = 10.0
"""How many seconds a call may wait for a limit.

A visitor of a website waits for it, and Discord has asked some
addresses for a rest of many hours.
"""

_LONGEST_READ: Final = 10.0
"""How many seconds Discord may be silent, for the same reason."""

_ABOUT_THE_TOKEN: Final = ("GET /users/@me", "GET /oauth2/@me")
"""Where a 401 surely means that the token is dead.

The first one needs `IDENTIFY`, but a missing scope has its own error.
"""

_MANY: Final = 1_000
"""How many tokens Phobos remembers at the same time."""

_FORBIDDEN: Final = (
    "The person did not allow this, or may not do it themselves."
)
_NOT_FOR_PEOPLE: Final = (
    "The token of the person works. So this call does not take the token of "
    "a person."
)


@runtime_checkable
class TokenSource(Protocol):
    """Something that knows the token of a person, and can renew it.

    `oauth.OAuthClient.person` has one. Write your own to keep the
    tokens in another way.
    """

    async def get_token(self) -> models.Secret:
        """Returns the access token for the next call."""
        ...

    async def replace_token(
        self, dead: models.Secret, /
    ) -> models.Secret | None:
        """Returns another token, because Discord refused one.

        Args:
            dead: The token that does not work.

        Returns:
            The new token. None if there is none, and then the person
            has to log in again.
        """
        ...


class _OneToken:
    """A token that nobody can renew."""

    def __init__(self, token: models.Secret) -> None:
        self._token = token

    async def get_token(self) -> models.Secret:
        return self._token

    async def replace_token(
        self, dead: models.Secret, /
    ) -> models.Secret | None:
        return None


class Crowd:
    """What Phobos knows about each token: its limits, and if it works.

    A website makes a new `PersonClient` for each request. If every one
    started without knowing any limit, a person who reloads a page often
    could make Discord block the whole website.
    """

    def __init__(self, url: str, connections: transport.Connections) -> None:
        """Starts without knowing anybody.

        Args:
            url: Where every path starts.
            connections: What all of them share.
        """
        self.connections = connections
        self._url = url
        self._transports: dict[models.Secret, transport.Transport] = {}

    def find(self, token: models.Secret) -> transport.Transport:
        """Returns what makes the calls with this token."""
        found = self._transports.pop(token, None) or transport.Transport(
            self._url,
            authorization=transport.authorize("Bearer", token),
            shared=self.connections,
            longest_wait=LONGEST_WAIT,
            longest_read=_LONGEST_READ,
        )
        # The one that nobody has used for the longest time comes first.
        self._transports[token] = found
        if len(self._transports) > _MANY:
            del self._transports[next(iter(self._transports))]
        return found


class PersonClient(base.Caller):
    """Makes calls for a person who logged in with Discord.

    Open it with `async with`. One from `oauth.OAuthClient.person` is
    open already.

    Most methods name the scope that they need. The person allows the
    scopes when they log in. What comes back cannot act, so
    `guild.create_role()` does not work: a person's token cannot do such
    things. For that, give the object to `models.connect` together with
    the client of your bot.

    A call that cannot start within 10 seconds raises. If a limit of
    Discord is in the way, that is an `errors.RateLimitedError`.
    """

    def __init__(
        self,
        token: str | models.Secret | models.AccessToken | TokenSource,
        *,
        url: str = base.URL,
        crowd: Crowd | None = None,
    ) -> None:
        """Prepares everything, but does not connect.

        Args:
            token: The access token, or something that knows it.
            url: Where the API is. Only tests need another place.
            crowd: Only `TokenClient.person` gives one. It shares the
                connections of another client.

        Raises:
            ValueError: This cannot be a token.
            errors.SignatureError: A method of the source is wrong.
        """
        self._is_guest = crowd is not None
        self._crowd = crowd or Crowd(
            url.rstrip("/"), transport.Connections(keeps_cookies=False)
        )
        # Some tools print the variables of a function that failed.
        if isinstance(token, str):
            token = models.Secret(token)
        elif isinstance(token, models.AccessToken):
            token = token.access_token
        elif not _is_known(token):
            kind = type(token).__name__
            del token  # It may be Discord's answer, with the token in it.
            raise ValueError(
                f"A {kind} is no token. Give what `exchange_code` returned. "
                "Something that keeps the token needs all methods of its "
                "class: `load` and `save` for an oauth.TokenStore, or "
                "`get_token` and `replace_token` for a restful.TokenSource. "
                "Only `oauth.OAuthClient.person` takes a TokenStore."
            )
        self._source: TokenSource = (
            _OneToken(_check(token))
            if isinstance(token, models.Secret)
            else _check_source(token)
        )

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        if not self._is_guest:
            await self._crowd.connections.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection that is its own."""
        if not self._is_guest:
            await self._crowd.connections.close()

    async def get_access_token(self) -> models.Secret:
        """Returns a token that works now, for a call of your bot.

        `RESTClient.add_guild_member` needs one.
        """
        return await self._source.get_token()

    async def get_current_user(self) -> models.User:
        """Returns the person. It needs the scope `IDENTIFY`.

        Remember them by their `id`. A name can change and belong to
        somebody else later. `email` and `verified` come only with the
        scope `EMAIL`, and not everybody has an address.
        """
        return await self._ask(models.User, "GET", "/users/@me")

    async def get_current_user_guilds(
        self, *, with_counts: models.Maybe[bool] = msgspec.UNSET
    ) -> list[models.Guild]:
        """Returns the servers of the person, with only a few fields.

        It needs the scope `GUILDS`. Nobody is in more servers than fit
        into one answer. `Guild.permissions` says what the person may do
        there.

        Args:
            with_counts: Whether to tell about how many members each
                has.
        """
        return await self._ask(
            list[models.Guild],
            "GET",
            "/users/@me/guilds",
            query=values.given(with_counts=with_counts),
        )

    async def get_current_user_guild_member(
        self, guild_id: int
    ) -> models.Member:
        """Returns what the person is in one server, with their roles.

        It needs the scope `GUILDS_MEMBERS_READ`. If they are not in the
        server, it raises `errors.NotFoundError`.
        """
        return await self._ask(
            models.Member,
            "GET",
            f"/users/@me/guilds/{values.number(guild_id)}/member",
        )

    async def get_current_user_connections(self) -> list[models.Connection]:
        """Returns the accounts that the person linked to Discord.

        It needs the scope `CONNECTIONS`.
        """
        return await self._ask(
            list[models.Connection], "GET", "/users/@me/connections"
        )

    async def get_current_user_application_entitlements(
        self,
        application_id: int,
        *,
        sku_ids: models.Maybe[Sequence[int]] = msgspec.UNSET,
        exclude_consumed: models.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.Entitlement]:
        """Returns what the person bought from an app.

        Args:
            application_id: The ID of your application.
            sku_ids: Only these things.
            exclude_consumed: Whether to leave out what is used up.
        """
        return await self._ask(
            list[models.Entitlement],
            "GET",
            f"/users/@me/applications/{values.number(application_id)}"
            "/entitlements",
            query=values.given(
                sku_ids=values.commas(sku_ids),
                exclude_consumed=exclude_consumed,
            ),
        )

    async def get_current_user_application_role_connection(
        self, application_id: int
    ) -> models.ApplicationRoleConnection:
        """Returns what your app told Discord about the person.

        It needs the scope `ROLE_CONNECTIONS_WRITE`.
        """
        return await self._ask(
            models.ApplicationRoleConnection,
            "GET",
            f"/users/@me/applications/{values.number(application_id)}"
            "/role-connection",
        )

    async def update_current_user_application_role_connection(
        self,
        application_id: int,
        *,
        platform_name: models.Maybe[str | None] = msgspec.UNSET,
        platform_username: models.Maybe[str | None] = msgspec.UNSET,
        metadata: models.Maybe[
            Mapping[str, str | int | datetime.datetime] | None
        ] = msgspec.UNSET,
    ) -> models.ApplicationRoleConnection:
        """Tells Discord about the person, so that servers give a role.

        It needs the scope `ROLE_CONNECTIONS_WRITE`. Before that, tell
        Discord once which values there are, with the method
        `update_application_role_connection_metadata_records` of a
        `RESTClient`.

        Args:
            application_id: The ID of your application.
            platform_name: Your game or website, up to 50 characters.
            platform_username: The name of the person there, up to 100
                characters.
            metadata: The values, by the keys of the records. `True`,
                numbers and times work as they are.

        Raises:
            ValueError: A time has no time zone.
        """
        return await self._ask(
            models.ApplicationRoleConnection,
            "PUT",
            f"/users/@me/applications/{values.number(application_id)}"
            "/role-connection",
            json=values.given(
                platform_name=platform_name,
                platform_username=platform_username,
                metadata=values.texts(metadata),
            ),
        )

    async def delete_current_user_application_role_connection(
        self, application_id: int
    ) -> None:
        """Makes Discord forget what your app said about the person.

        It needs the scope `ROLE_CONNECTIONS_WRITE`.
        """
        await self.request(
            "DELETE",
            f"/users/@me/applications/{values.number(application_id)}"
            "/role-connection",
        )

    async def get_current_authorization_information(
        self,
    ) -> models.AuthorizationInformation:
        """Returns what the token is good for, and until when.

        If somebody hands you a token, look at `application` before you
        believe it. It may come from another app.
        """
        return await self._ask(
            models.AuthorizationInformation, "GET", "/oauth2/@me"
        )

    async def edit_application_command_permissions(
        self,
        application_id: int,
        guild_id: int,
        command_id: int,
        *,
        permissions: Sequence[models.ApplicationCommandPermissions],
    ) -> models.GuildApplicationCommandPermissions:
        """Changes who can use a command in a server, and where.

        A bot cannot do this. It needs the scope
        `APPLICATIONS_COMMANDS_PERMISSIONS_UPDATE` from a person who may
        manage the server and its roles.

        Args:
            application_id: The ID of your application.
            guild_id: The server.
            command_id: The command, or the ID of your application for
                all commands together.
            permissions: Everything that counts from now on, up to 100.
                The old ones are gone.
        """
        return await self._ask(
            models.GuildApplicationCommandPermissions,
            "PUT",
            f"/applications/{values.number(application_id)}"
            f"/guilds/{values.number(guild_id)}"
            f"/commands/{values.number(command_id)}/permissions",
            json={"permissions": permissions},
        )

    @override
    async def _call(self, call: calls.Call) -> bytes:
        """Makes a call. If the token is dead, it tries once more."""
        token = await self._source.get_token()
        deadline = time.monotonic() + LONGEST_WAIT
        answer = await self._try(call, token, deadline)
        if isinstance(answer, bytes):
            return answer
        if isinstance(self._source, _OneToken):
            raise _explain(
                errors.UnauthorizedError, call, answer, responses.OF_A_PERSON
            )
        started = time.monotonic()
        fresh = await self._source.replace_token(token)
        deadline += time.monotonic() - started  # No limit was in the way.
        if fresh is not None:
            answer = await self._try(call, fresh, deadline)
            if isinstance(answer, bytes):
                return answer
        # A new token cannot be too old. So the account is blocked, or
        # the person took everything back just now.
        raise _explain(errors.LoginNeededError, call, answer)

    async def _try(
        self, call: calls.Call, token: models.Secret, deadline: float
    ) -> bytes | errors.UnauthorizedError:
        """Makes a call with one token.

        Returns:
            The JSON of the answer. An error means that the token is
            dead, and another one may work.
        """
        caller = self._crowd.find(token)
        try:
            return await caller.call(call, deadline=deadline)
        except errors.MissingScopeError:
            raise
        except errors.ForbiddenError as error:
            # What the class advises is for a bot.
            raise _explain(
                errors.ForbiddenError, call, error, _FORBIDDEN
            ) from None
        except errors.UnauthorizedError as error:
            refusal = error
        is_sure = (
            refusal.code == responses.TOKEN_OF_A_PERSON
            or str(call.route) in _ABOUT_THE_TOKEN
        )
        if not is_sure and await _is_alive(caller, deadline):
            raise _explain(
                errors.UnauthorizedError, call, refusal, _NOT_FOR_PEOPLE
            )
        # Discord blocks an address that keeps trying.
        caller.stop(refusal)
        return refusal


async def _is_alive(caller: transport.Transport, deadline: float) -> bool:
    """Whether a token still works.

    Discord gives a 401 also for calls that only a bot can make.
    """
    route = routes.Route("GET", "/oauth2/@me")
    try:
        await caller.call(calls.Call(route=route), deadline=deadline)
    except errors.UnauthorizedError:
        return False
    return True


def _explain[E: errors.HTTPError](
    kind: type[E], call: calls.Call, error: errors.HTTPError, advice: str = ""
) -> E:
    """Writes an error of Discord again, for a person and not a bot."""
    return kind(
        str(call.route),
        status=error.status,
        code=error.code,
        text=error.text,
        advice=advice or None,
    )


def _is_known(token: object) -> bool:
    return isinstance(token, models.Secret | TokenSource)


def _check(token: models.Secret) -> models.Secret:
    text = token.reveal()
    if not text or not text.isprintable() or " " in text:
        del token, text
        raise ValueError(
            "The access token is missing, or it has a space or a line break "
            "in it. It is in `AccessToken.access_token`."
        )
    return token


def _check_source(source: TokenSource) -> TokenSource:
    """Finds a mistake now, and not when the first token ends."""
    for method, given in (
        (source.get_token, ()),
        (source.replace_token, ("dead",)),
    ):
        if problem := callables.find_waiting_problem(method, *given):
            raise errors.SignatureError(problem)
    return source
