"""The only file of the gateway that knows aiohttp."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
from typing import Final, Literal
import urllib.parse
import zlib

import aiohttp

from phobos import errors

_OPEN_SECONDS: Final = 20.0
_CLOSE_SECONDS: Final = 2.0
_DATA: Final = frozenset({aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY})
_REDIRECTS: Final = range(300, 400)
_END_OF_MESSAGE: Final = b"\x00\x00\xff\xff"


class LostError(errors.PhobosError):
    """The connection ended. The client handles this, never the user."""

    def __init__(
        self, reason: str, *, code: int | None = None, pause: float = 0.0
    ) -> None:
        """Stores what the client needs to go on.

        Args:
            reason: A sentence for the log.
            code: Discord's close code, if it sent one.
            pause: How many seconds to wait at least.
        """
        super().__init__(reason)
        self.code = code
        self.pause = pause
        self.lived = 0.0
        """How many seconds ago Discord accepted us, or 0 if never."""


class Inflater:
    """Joins and unpacks compressed pieces. Each socket has its own."""

    def __init__(self) -> None:
        """Starts with an empty memory."""
        self._memory = zlib.decompressobj()
        self._pieces = bytearray()

    def feed(self, piece: bytes) -> bytes | None:
        """Returns a whole message, or `None` while a piece is missing.

        Raises:
            LostError: The data is broken. Nothing after it can be read.
        """
        self._pieces += piece
        if not self._pieces.endswith(_END_OF_MESSAGE):
            return None
        try:
            whole = self._memory.decompress(self._pieces)
        except zlib.error as error:
            raise LostError(f"Discord sent broken data: {error}.") from error
        self._pieces.clear()
        return whole


class Socket:
    """Moves whole messages, and ends only with a `LostError`."""

    def __init__(
        self, raw: aiohttp.ClientWebSocketResponse[Literal[False]]
    ) -> None:
        """Wraps an open socket that leaves text as bytes."""
        self._raw = raw
        self._inflater = Inflater()
        self._has_goodbye = False

    async def receive(self) -> bytes:
        """Waits for the next whole message.

        Raises:
            LostError: The connection ended.
        """
        while True:
            try:
                message = await self._raw.receive()
            except ConnectionError as error:
                # aiohttp answers a PING in there, on a dead line too.
                raise LostError("The network cut it.") from error
            if message.type is aiohttp.WSMsgType.TEXT:
                text: bytes = message.data
                return text
            if message.type is aiohttp.WSMsgType.BINARY:
                whole = self._inflater.feed(message.data)
                if whole is not None:
                    return whole
            elif message.type is aiohttp.WSMsgType.CLOSE:
                self._has_goodbye = True
                raise LostError(
                    f"Discord closed it with code {message.data} "
                    f"({message.extra or 'no reason'}).",
                    code=message.data,
                )
            elif message.type is aiohttp.WSMsgType.ERROR:
                raise LostError(f"The data was broken: {message.data}.")
            else:
                raise LostError("The network cut it without a close code.")

    async def send(self, raw: bytes) -> None:
        """Sends one message.

        Raises:
            LostError: The connection ended.
        """
        try:
            await self._raw.send_frame(raw, aiohttp.WSMsgType.TEXT)
        except ConnectionError as error:
            raise LostError("The network cut it while sending.") from error

    async def close(self, code: int) -> None:
        """Says goodbye, and waits a moment for the answer.

        Nobody may wait in `receive` at the same time.
        """
        if not self._has_goodbye:
            # aiohttp's `close` does not always wait for the answer. If
            # it hangs up too early, Discord may never see the code.
            with contextlib.suppress(ConnectionError, TimeoutError):
                async with asyncio.timeout(_CLOSE_SECONDS):
                    await self._raw.send_frame(
                        code.to_bytes(2), aiohttp.WSMsgType.CLOSE
                    )
                    while (await self._raw.receive()).type in _DATA:
                        pass
        # This frees the line. Without `code`, aiohttp would send 1000.
        await self._raw.close(code=code)


@contextlib.asynccontextmanager
async def connect(url: str, *, compress: bool) -> AsyncGenerator[Socket]:
    """Opens a socket, and frees everything at the end.

    Call `Socket.close` before that, because Discord cares about the
    close code.

    Args:
        url: Discord's address, without a query.
        compress: Whether Discord packs its data.

    Raises:
        LostError: Nobody answered, or somebody pointed elsewhere.
    """
    query = {"v": "10", "encoding": "json"}
    if compress:
        query["compress"] = "zlib-stream"
    address = f"{url.rstrip('/')}/?{urllib.parse.urlencode(query)}"
    lines = _Lines()
    # The first one gets the response last, when it is remembered.
    middlewares = (_stay_here, lines.add)
    async with aiohttp.ClientSession(middlewares=middlewares) as http:
        with contextlib.closing(lines):
            yield Socket(await _open(http, address))


class _Lines:
    """Closes what aiohttp leaves open.

    After a cut line, or a goodbye that somebody cancels, a web socket
    does not free its connection. Python would complain about it later.
    """

    def __init__(self) -> None:
        self._responses: list[aiohttp.ClientResponse] = []

    async def add(
        self,
        request: aiohttp.ClientRequest,
        handler: aiohttp.ClientHandlerType,
    ) -> aiohttp.ClientResponse:
        """Remembers the response under each web socket."""
        response = await handler(request)
        self._responses.append(response)
        return response

    def close(self) -> None:
        """Frees every connection. A second time does nothing."""
        for response in self._responses:
            response.close()


async def _stay_here(
    request: aiohttp.ClientRequest, handler: aiohttp.ClientHandlerType
) -> aiohttp.ClientResponse:
    """Stops aiohttp from going where a redirect points.

    Another server must not get the token.
    """
    response = await handler(request)
    if response.status in _REDIRECTS:
        raise LostError(
            "The server points to another address (status "
            f"{response.status}), but Phobos does not take the token there. "
            "Check `url`, or a proxy on the way."
        )
    return response


async def _open(
    http: aiohttp.ClientSession, address: str
) -> aiohttp.ClientWebSocketResponse[Literal[False]]:
    """Connects to an address, and turns every problem into a loss."""
    try:
        async with asyncio.timeout(_OPEN_SECONDS):
            return await http.ws_connect(
                address,
                # aiohttp would answer every close with 1000, and that
                # code ends the session.
                autoclose=False,
                decode_text=False,
                # Large servers need more than aiohttp's 4 MiB.
                max_msg_size=0,
            )
    except TimeoutError:
        raise LostError(
            f"Nobody answered within {_OPEN_SECONDS} seconds."
        ) from None
    except LostError:
        raise
    except Exception as error:
        # Discord sends addresses too. A broken one can raise nearly
        # anything here, for example an `IndexError`.
        raise LostError(f"{type(error).__name__}: {error}.") from error
