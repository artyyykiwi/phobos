"""Makes calls: waits for the limits, tries again, and raises."""

import asyncio
from collections.abc import Sequence
import datetime
import logging
import time
from typing import Final
import urllib.parse

import aiohttp

import phobos
from phobos import errors
from phobos import models
from phobos.restful import calls
from phobos.restful import gates
from phobos.restful import responses
from phobos.restful import routes

_log = logging.getLogger(__name__)

VERSION: Final = "v10"
"""The version of Discord's API that Phobos speaks."""

PAUSES: Final = (0.5, 1.0, 2.0)
"""How long to wait before each new try, when Discord has trouble."""

# There is no limit for the whole call, because a large file takes time.
_TIMEOUT: Final = aiohttp.ClientTimeout(
    total=None, sock_connect=10, sock_read=30
)

_NEVER_SENT: Final = (
    aiohttp.ClientConnectorError,
    aiohttp.ConnectionTimeoutError,
)
"""With these, Discord surely has not seen the call."""


class Transport:
    """One connection to Discord's API, with its limits."""

    def __init__(
        self, url: str, *, token: models.Secret | None = None
    ) -> None:
        """Prepares everything, but does not connect.

        Args:
            url: Where every path starts.
            token: The bot's token, if the calls need one.
        """
        self._url = url
        self._token = token
        self._gates = gates.Gates()
        self._session: aiohttp.ClientSession | None = None
        self._stopped_by: errors.HTTPError | None = None

    async def open(self) -> None:
        """Gets ready for calls.

        Raises:
            errors.AlreadyUsedError: It is open now.
        """
        if self._session is not None:
            raise errors.AlreadyUsedError(
                "This client is open already. Use it, or make another one."
            )
        self._session = aiohttp.ClientSession(
            timeout=_TIMEOUT,
            headers={"User-Agent": _user_agent()},
            middlewares=(_try_only_once,),
        )

    async def close(self) -> None:
        """Closes every connection."""
        session, self._session = self._session, None
        if session is not None:
            await session.close()

    def stop(self, reason: errors.HTTPError) -> None:
        """Makes every later call raise the same error.

        Discord blocks the address of a program that keeps trying with a
        token that is wrong.
        """
        self._stopped_by = reason

    async def call(self, call: calls.Call) -> bytes:
        """Makes one call, and tries again when that is safe.

        A lost answer to a call that Discord must not get twice is an
        error at once, because nobody knows if Discord did the work.

        Returns:
            The JSON of the answer, or nothing.

        Raises:
            errors.HTTPError: Discord refused the call.
            errors.UnreachableError: The connection failed.
            errors.NotConnectedError: The client is not open.
        """
        pauses = iter(PAUSES)
        may_be_done = False  # Whether an earlier try may have arrived.
        while True:
            try:
                response = await self._try(call)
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
                    _log.warning(
                        "%s: too many calls. Waiting %.2f s.",
                        call.route,
                        wait.seconds,
                    )
                    await self._gates.hold_back(call.route, wait)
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
            if pause is None or not is_safe:
                raise problem
            _log.warning("%s Trying again in %.1f s.", problem, pause)
            await asyncio.sleep(pause)
            may_be_done = may_be_done or may_have_arrived

    async def _try(self, call: calls.Call) -> responses.Response:
        """Waits for the limits, and makes the call once."""
        async with self._gates.turn(call.route):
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
        async with session.request(
            call.route.method,
            self._url + call.route.path,
            params=_write_query(call.query),
            data=call.body.write(),
            headers=self._write_headers(call),
            # Another server must not get the token or the message.
            allow_redirects=False,
        ) as response:
            return responses.Response(
                status=response.status,
                headers=response.headers,
                body=await response.read(),
            )

    def _check_open(self, route: routes.Route) -> aiohttp.ClientSession:
        """Returns the session, if calls are possible now."""
        if self._session is None:
            raise errors.NotConnectedError(
                "The client is not open. Use it inside `async with`."
            )
        if (reason := self._stopped_by) is not None:
            raise type(reason)(
                str(route),
                status=reason.status,
                code=reason.code,
                text=reason.text,
            )
        return self._session

    def _write_headers(self, call: calls.Call) -> dict[str, str]:
        headers: dict[str, str] = {}
        if call.reason is not None:
            headers["X-Audit-Log-Reason"] = urllib.parse.quote(call.reason)
        # The token comes last, because broken text can raise above, and
        # some tools print the variables of a function that failed. A
        # token in the path is enough, so the bot's stays at home.
        if self._token is not None and not call.route.has_token:
            headers["Authorization"] = "Bot " + self._token.reveal()
        return headers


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
