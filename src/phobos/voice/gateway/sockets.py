"""The only file of the voice part that knows aiohttp."""

import asyncio
from collections.abc import AsyncGenerator, Mapping
import contextlib
from typing import Final

import aiohttp

from phobos import errors

_OPEN_SECONDS: Final = 20.0
_CLOSE_SECONDS: Final = 2.0
_DATA: Final = frozenset({aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY})
_REDIRECTS: Final = range(300, 400)

# Phobos never continues a call, so Discord can always forget it.
_GOODBYE: Final = 1000

_REASONS: Final[Mapping[int, str]] = {
    4004: "The token is wrong or too old.",
    4006: "The session is no longer valid.",
    4009: "The session timed out.",
    4011: "Discord does not know this voice server.",
    4014: (
        "The bot was moved or removed, or it left the channel, or its main "
        "gateway session is gone."
    ),
    4015: "Discord's voice server crashed.",
    4017: "This channel needs a newer encryption. Update davey.",
    4021: "The bot did too much in a short time.",
    4022: "The channel is gone, or its voice server changed.",
}


class Socket:
    """Moves whole messages, and ends only with a `VoiceClosedError`."""

    def __init__(self, raw: aiohttp.ClientWebSocketResponse) -> None:
        """Wraps an open socket."""
        self._raw = raw
        self._has_goodbye = False

    async def receive(self) -> str | bytes:
        """Waits for the next message, which is text or binary.

        Raises:
            errors.VoiceClosedError: The connection ended.
        """
        try:
            message = await self._raw.receive()
        except ConnectionError as error:
            # aiohttp answers a PING in there, on a dead line too.
            raise errors.VoiceClosedError("The network cut it.") from error
        if message.type in _DATA:
            data: str | bytes = message.data
            return data
        if message.type is aiohttp.WSMsgType.CLOSE:
            self._has_goodbye = True
            code: int = message.data
            text = _REASONS.get(code) or message.extra or "It gave no reason."
            raise errors.VoiceClosedError(
                f"Discord closed it with code {code}. {text}", code=code
            )
        if message.type is aiohttp.WSMsgType.ERROR:
            raise errors.VoiceClosedError(
                f"The data was broken: {message.data}."
            )
        raise errors.VoiceClosedError(
            "The network cut it without a close code."
        )

    async def send(self, message: str | bytes) -> None:
        """Sends one message, as text or binary.

        Raises:
            errors.VoiceClosedError: The connection ended.
        """
        try:
            if isinstance(message, str):
                await self._raw.send_str(message)
            else:
                await self._raw.send_bytes(message)
        except ConnectionError as error:
            raise errors.VoiceClosedError(
                "The network cut it while sending."
            ) from error

    async def close(self) -> None:
        """Says goodbye, and waits a moment for the answer.

        Nobody may wait in `receive` at the same time.
        """
        if not self._has_goodbye:
            # aiohttp's `close` does not always wait for the answer. If
            # it hangs up too early, Discord may never see the code.
            with contextlib.suppress(ConnectionError, TimeoutError):
                async with asyncio.timeout(_CLOSE_SECONDS):
                    await self._raw.send_frame(
                        _GOODBYE.to_bytes(2), aiohttp.WSMsgType.CLOSE
                    )
                    while (await self._raw.receive()).type in _DATA:
                        pass
        await self._raw.close()  # This frees the line.


@contextlib.asynccontextmanager
async def connect(url: str) -> AsyncGenerator[Socket]:
    """Opens a socket, and frees everything at the end.

    Args:
        url: Discord's address, without a query.

    Raises:
        errors.VoiceClosedError: Nobody answered, or somebody pointed
            elsewhere.
    """
    responses: list[aiohttp.ClientResponse] = []

    async def remember(
        request: aiohttp.ClientRequest, handler: aiohttp.ClientHandlerType
    ) -> aiohttp.ClientResponse:
        """Keeps the response under the web socket."""
        response = await handler(request)
        responses.append(response)
        return response

    # The first one gets the response last, when it is remembered.
    middlewares = (_stay_here, remember)
    async with aiohttp.ClientSession(middlewares=middlewares) as http:
        try:
            socket = Socket(await _open(http, f"{url.rstrip('/')}/?v=8"))
            try:
                yield socket
            finally:
                await socket.close()
        finally:
            # After a cut line, or a goodbye that somebody cancels, a
            # web socket does not free its connection.
            for response in responses:
                response.close()


async def _stay_here(
    request: aiohttp.ClientRequest, handler: aiohttp.ClientHandlerType
) -> aiohttp.ClientResponse:
    """Stops aiohttp from going where a redirect points.

    Another server must not get the token of the call.
    """
    response = await handler(request)
    if response.status in _REDIRECTS:
        raise errors.VoiceClosedError(
            "The voice server points to another address (status "
            f"{response.status}), but Phobos does not take the token there. "
            "Join again, or look for a proxy on the way."
        )
    return response


async def _open(
    http: aiohttp.ClientSession, address: str
) -> aiohttp.ClientWebSocketResponse:
    """Connects to an address. Every problem becomes one error."""
    try:
        async with asyncio.timeout(_OPEN_SECONDS):
            # aiohttp would answer a close by itself, and hide its code.
            return await http.ws_connect(address, autoclose=False)
    except TimeoutError:
        raise errors.VoiceClosedError(
            f"Nobody answered within {_OPEN_SECONDS} seconds."
        ) from None
    except errors.VoiceClosedError:
        raise
    except Exception as error:
        # Discord sends the address. A broken one can raise anything.
        raise errors.VoiceClosedError(
            f"Could not connect. {type(error).__name__}: {error}."
        ) from error
