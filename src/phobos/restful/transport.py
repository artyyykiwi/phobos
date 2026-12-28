"""Makes calls: waits for the limits, tries again, and raises."""

import asyncio
from collections.abc import Sequence
import datetime
import logging
import math
import time
from typing import Final
import urllib.parse

import aiohttp
import msgspec

import phobos
from phobos import errors
from phobos import models
from phobos.restful import calls
from phobos.restful import downloads
from phobos.restful import gates
from phobos.restful import limits
from phobos.restful import responses
from phobos.restful import routes

_log = logging.getLogger(__name__)

VERSION: Final = "v10"
"""The version of Discord's API that Phobos speaks."""

PAUSES: Final = (0.5, 1.0, 2.0)
"""How long to wait before each new try, when Discord has trouble."""

LONGEST_READ: Final = 30.0
"""How many seconds Discord may be silent."""

_LONGEST_REASON: Final = 512
"""How many characters the reason in an audit log can have."""

_NEVER_SENT: Final = (
    aiohttp.ClientConnectorError,
    aiohttp.ConnectionTimeoutError,
)
"""With these, Discord surely has not seen the call."""


class Connections:
    """The open connections. Several transports can share them."""

    def __init__(self, *, keeps_cookies: bool = True) -> None:
        """Starts without any.

        Args:
            keeps_cookies: Whether a cookie from one answer goes along
                with the next call. It must not if the next call may be
                for somebody else.
        """
        self._keeps_cookies = keeps_cookies
        self._session: aiohttp.ClientSession | None = None
        self.address = limits.Limit()
        """Blocked when Discord blocks this computer, not one token."""
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def session(self) -> aiohttp.ClientSession:
        """What makes the requests.

        Raises:
            errors.NotConnectedError: Nothing is open.
        """
        if self._session is None:
            raise errors.NotConnectedError(
                "The client is not open. Use it inside `async with`."
            )
        if self._loop is not asyncio.get_running_loop():
            raise errors.NotConnectedError(
                "The client was opened in another event loop, and that one "
                "may be closed. Some web frameworks use a new one for each "
                "request. Open the client inside the function then, with "
                "`async with`."
            )
        return self._session

    async def open(self) -> None:
        """Gets ready for calls.

        Raises:
            errors.AlreadyUsedError: It is open now.
        """
        if self._session is not None:
            raise errors.AlreadyUsedError(
                "This client is open already. Use it, or make another one."
            )
        self._loop = asyncio.get_running_loop()
        self._session = aiohttp.ClientSession(
            headers={"User-Agent": _user_agent()},
            middlewares=(_try_only_once,),
            cookie_jar=None
            if self._keeps_cookies
            else aiohttp.DummyCookieJar(),
        )

    async def close(self) -> None:
        """Closes every connection."""
        session, self._session = self._session, None
        if session is not None:
            await session.close()


class Transport:
    """Makes calls for one bot, one app or one person."""

    def __init__(
        self,
        url: str,
        *,
        authorization: models.Secret | None = None,
        shared: Connections | None = None,
        longest_wait: float = math.inf,
        longest_read: float | None = None,
    ) -> None:
        """Prepares everything, but does not connect.

        Args:
            url: Where every path starts.
            authorization: Who asks, from `authorize`. Without it, the
                token is in the path or in the data.
            shared: Connections that somebody else opens and closes.
                Without them, it has its own.
            longest_wait: After so many seconds, a call does not start
                any more, and it is not tried again.
            longest_read: How many seconds Discord may be silent, if not
                as long as usual.
        """
        self._url = url
        self._authorization = authorization
        self._is_guest = shared is not None
        self._connections = shared or Connections()
        self._longest_wait = longest_wait
        self._timeout = aiohttp.ClientTimeout(
            total=None,  # A large file takes its time.
            # This is also the wait for a free connection.
            connect=None if longest_wait == math.inf else longest_wait,
            sock_connect=10,
            sock_read=LONGEST_READ if longest_read is None else longest_read,
        )
        self._gates = gates.Gates()
        self._stopped_by: errors.HTTPError | None = None
        self._stopped_until = -math.inf

    async def open(self) -> None:
        """Gets ready for calls.

        Raises:
            errors.AlreadyUsedError: It is open now.
        """
        if not self._is_guest:
            await self._connections.open()

    async def close(self) -> None:
        """Closes every connection that is its own."""
        if not self._is_guest:
            await self._connections.close()

    def stop(
        self, reason: errors.HTTPError, *, seconds: float = math.inf
    ) -> None:
        """Makes every later call raise the same error.

        Discord blocks the address of a program that keeps trying with a
        token that is wrong.

        Args:
            reason: What Discord said.
            seconds: How long. If it has stopped already, nothing
                changes. Or many callers would make it last for ever.
        """
        now = time.monotonic()
        if now >= self._stopped_until:
            # An error that was raised holds on to everything around it.
            self._stopped_by = _write_again(reason, "")
            self._stopped_until = now + seconds

    async def call(
        self, call: calls.Call, *, deadline: float | None = None
    ) -> bytes:
        """Makes one call, and tries again when that is safe.

        A lost answer to a call that Discord must not get twice is an
        error at once, because nobody knows if Discord did the work.

        Args:
            call: What to ask.
            deadline: When the call must have started. Without it, the
                time begins now.

        Returns:
            The JSON of the answer, or nothing.

        Raises:
            errors.HTTPError: Discord refused the call.
            errors.RateLimitedError: The wait would be too long.
            errors.UnreachableError: The connection failed.
            errors.NotConnectedError: The client is not open.
        """
        call = _shorten_reason(call)
        pauses = iter(PAUSES)
        may_be_done = False  # Whether an earlier try may have arrived.
        if deadline is None:
            deadline = time.monotonic() + self._longest_wait
        while True:
            try:
                response = await self._try(call, deadline)
            except (aiohttp.ClientError, TimeoutError) as error:
                # Only the kind of error is safe to show. The text may
                # have the whole URL, and with it a token.
                kind = type(error).__name__
                problem: errors.PhobosError = errors.UnreachableError(
                    f"{call.route}: the connection to Discord failed ({kind})."
                )
                may_have_arrived = not isinstance(error, _NEVER_SENT)
                is_safe = call.can_repeat or not may_have_arrived
            else:
                if response.is_good:
                    return response.body
                if wait := responses.read_wait(response):
                    until = time.monotonic() + wait.seconds
                    _log.warning(
                        "%s: too many calls. %s %.2f s.",
                        call.route,
                        "Waiting"
                        if until <= deadline
                        else "Discord wants none for",
                        wait.seconds,
                    )
                    if wait.scope is responses.Scope.ADDRESS:
                        self._connections.address.block(until)
                    await self._gates.hold_back(call.route, wait, deadline)
                    continue
                refusal = responses.read_error(call.route, response)
                if may_be_done and refusal.code == call.done_code:
                    return b""
                problem = refusal
                may_have_arrived = True
                is_safe = call.can_repeat and isinstance(
                    refusal, errors.ServerError
                )
            pause = next(pauses, None)
            if (
                pause is None
                or not is_safe
                or time.monotonic() + pause > deadline
            ):
                raise problem
            _log.warning("%s Trying again in %.1f s.", problem, pause)
            await asyncio.sleep(pause)
            may_be_done = may_be_done or may_have_arrived

    async def download(self, url: str, *, most: int) -> bytes:
        """Loads a file from Discord, without saying who asks.

        The limits are only for the API, so it waits for none of them.

        Raises:
            errors.HTTPError: The file is not there.
            errors.PayloadTooLargeError: It is larger than `most`.
            errors.UnreachableError: The connection failed.
            errors.NotConnectedError: The client is not open.
            ValueError: This is no address of a file on Discord.
        """
        return await downloads.load(self._connections.session, url, most=most)

    async def _try(
        self, call: calls.Call, deadline: float
    ) -> responses.Response:
        """Waits for the limits, and makes the call once."""
        # Now, because a caller from another event loop must not touch
        # the queue. And again after the wait.
        self._check_open(call.route)
        async with self._gates.turn(call.route, deadline):
            await self._wait_for_address(call.route, deadline)
            session = self._check_open(call.route)
            started = time.monotonic()
            try:
                response = await self._send(session, call)
            except _NEVER_SENT:
                raise
            except (
                aiohttp.ClientError,
                TimeoutError,
                asyncio.CancelledError,
            ):
                self._gates.lose(call.route)
                raise
            self._gates.learn(call.route, response)
        _log.debug(
            "%s: %d after %.0f ms",
            call.route,
            response.status,
            (time.monotonic() - started) * 1000,
        )
        return response

    async def _send(
        self, session: aiohttp.ClientSession, call: calls.Call
    ) -> responses.Response:
        try:
            return await self._ask(session, call)
        except BaseException as error:
            # The variables of aiohttp have the token as text, and some
            # tools print them. This cuts them off, also from the
            # cancel behind a time limit of the caller.
            raise error.with_traceback(None)  # noqa: B904

    async def _ask(
        self, session: aiohttp.ClientSession, call: calls.Call
    ) -> responses.Response:
        # Only `_send` may call this. Whoever prints `response` sees the
        # whole address, and in some of them is a token.
        async with session.request(
            call.route.method,
            self._url + call.route.path,
            params=_write_query(call.query),
            data=call.body.write(),
            headers=self._write_headers(call),
            timeout=self._timeout,
            # Another server must not get the token or the message.
            allow_redirects=False,
        ) as response:
            return responses.Response(
                status=response.status,
                headers=response.headers,
                body=await response.read(),
            )

    async def _wait_for_address(
        self, route: routes.Route, deadline: float
    ) -> None:
        """Waits while Discord blocks this computer.

        The others who share the connections must not try it too.
        """
        address = self._connections.address
        while rest := address.pause(time.monotonic()):
            if time.monotonic() + rest > deadline:
                raise errors.RateLimitedError(str(route), seconds=rest)
            await asyncio.sleep(rest)

    def _check_open(self, route: routes.Route) -> aiohttp.ClientSession:
        """Returns the session, if calls are possible now."""
        session = self._connections.session
        is_stopped = time.monotonic() < self._stopped_until
        if is_stopped and self._stopped_by is not None:
            raise _write_again(self._stopped_by, str(route))
        return session

    def _write_headers(self, call: calls.Call) -> dict[str, str]:
        headers: dict[str, str] = {}
        if call.reason:
            headers["X-Audit-Log-Reason"] = urllib.parse.quote(call.reason)
        # The token comes last, because broken text can raise above, and
        # some tools print the variables of a function that failed. A
        # token in the path is enough, so the bot's stays at home.
        if self._authorization is not None and not call.route.has_token:
            headers["Authorization"] = self._authorization.reveal()
        return headers


def authorize(kind: str, token: models.Secret) -> models.Secret:
    """Writes who asks, in the form that Discord reads.

    Args:
        kind: The word before the token, such as `Bot` or `Bearer`.
        token: The token.
    """
    return models.Secret(f"{kind} {token.reveal()}")


def _shorten_reason(call: calls.Call) -> calls.Call:
    """Cuts a reason that is too long for Discord.

    It often comes from a person who used a command. A ban must not fail
    because somebody wrote too much. An empty reason is none.
    """
    reason = call.reason or ""
    if not reason.strip():
        reason = ""
    if len(reason) > _LONGEST_REASON:
        _log.warning(
            "%s: the reason has %d characters. The audit log takes %d, so "
            "the rest is cut off.",
            call.route,
            len(reason),
            _LONGEST_REASON,
        )
    return msgspec.structs.replace(call, reason=reason[:_LONGEST_REASON])


def _write_again(error: errors.HTTPError, call: str) -> errors.HTTPError:
    """Makes the same error for another call."""
    if isinstance(error, errors.OAuthError):
        return errors.OAuthError(
            call,
            status=error.status,
            error=error.error,
            text=error.text.removeprefix(error.error).removeprefix(": "),
        )
    return type(error)(
        call,
        status=error.status,
        code=error.code,
        text=error.text,
        advice=error.advice,
    )


def _write_query(
    query: calls.Query,
) -> dict[str, str | int | Sequence[str | int]]:
    """Writes what aiohttp cannot write: yes, no and times."""
    written: dict[str, str | int | Sequence[str | int]] = {}
    for name, value in query.items():
        if isinstance(value, bool):
            written[name] = str(value).lower()
        elif isinstance(value, datetime.datetime):
            written[name] = value.isoformat()
        else:
            written[name] = value
    return written


async def _try_only_once(
    request: aiohttp.ClientRequest, handler: aiohttp.ClientHandlerType
) -> aiohttp.ClientResponse:
    """Stops aiohttp from trying again by itself.

    It does that for some calls when a connection dies. The limits do
    not count such a try, so only `Transport.call` may decide it. After
    these two errors aiohttp tries again. After their base class it does
    not.
    """
    try:
        return await handler(request)
    except _NEVER_SENT:
        raise
    except (aiohttp.ClientOSError, aiohttp.ServerDisconnectedError) as error:
        raise aiohttp.ClientConnectionError from error


def _user_agent() -> str:
    """Says who calls. Discord may block programs that do not."""
    address = "https://github.com/artyyykiwi/phobos"
    return f"DiscordBot ({address}, {phobos.__version__})"
