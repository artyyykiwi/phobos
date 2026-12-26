"""The line that carries the sound (UDP)."""

import asyncio
from collections.abc import Callable
import struct
from typing import Final, Self, override

from phobos import errors

_DISCOVERY: Final = struct.Struct(">HHI64sH")
_REQUEST: Final = 1
_ANSWER: Final = 2
_LENGTH: Final = 70  # Without the first two fields.
_TRIES: Final = 10
_TRY_SECONDS: Final = 1.0
_KEEP_OPEN: Final = bytes(8)
_KEEP_OPEN_SECONDS: Final = 5.0


class Line(asyncio.DatagramProtocol):
    """Sends and receives packets. Each one can get lost.

    From time to time it sends a few bytes on its own. Without them, a
    router forgets the line while the bot is silent, and then the bot
    hears nobody any more.
    """

    def __init__(self, listener: Callable[[bytes], None]) -> None:
        """Prepares a line. `open` makes a working one.

        Args:
            listener: Gets every packet, but no answers to `discover`.
        """
        self._listener = listener
        self._clock = asyncio.get_running_loop()
        self._address: asyncio.Future[tuple[str, int]] = (
            self._clock.create_future()
        )
        self._transport: asyncio.DatagramTransport | None = None
        self._timer: asyncio.TimerHandle | None = None

    @classmethod
    async def open(
        cls, host: str, port: int, listener: Callable[[bytes], None]
    ) -> Self:
        """Opens a line to one address, and hears nobody else.

        Raises:
            errors.VoiceClosedError: This computer has no way there.
        """
        loop = asyncio.get_running_loop()
        try:
            transport, line = await loop.create_datagram_endpoint(
                lambda: cls(listener), remote_addr=(host, port)
            )
        except (OSError, ValueError) as error:  # Not every text is a host.
            raise errors.VoiceClosedError(
                f"Could not open a line for the sound. {error}."
            ) from error
        line._transport = transport
        line._keep_open()
        return line

    @override
    def datagram_received(self, data: bytes, addr: object) -> None:
        """Looks at a packet. asyncio calls this."""
        if len(data) == _DISCOVERY.size and data[:2] == _ANSWER.to_bytes(2):
            _, _, _, host, port = _DISCOVERY.unpack(data)
            text = host.partition(b"\0")[0].decode("ascii", "replace")
            if not self._address.done():
                self._address.set_result((text, port))
        else:
            self._listener(data)

    def send(self, raw: bytes) -> None:
        """Sends a packet."""
        if self._transport is not None:
            self._transport.sendto(raw)

    def close(self) -> None:
        """Frees the line."""
        if self._timer is not None:
            self._timer.cancel()
        if self._transport is not None:
            self._transport.abort()

    async def discover(self, ssrc: int) -> tuple[str, int]:
        """Asks Discord which address it sees.

        A router can change the address, so the bot cannot know it.

        Args:
            ssrc: The bot's own number.

        Raises:
            errors.VoiceClosedError: No answer came.
        """
        request = _DISCOVERY.pack(_REQUEST, _LENGTH, ssrc, b"", 0)
        for _ in range(_TRIES):  # A packet can get lost.
            self.send(request)
            done, _ = await asyncio.wait([self._address], timeout=_TRY_SECONDS)
            if done:
                return self._address.result()
        raise errors.VoiceClosedError(
            "Discord did not answer over UDP. A firewall may block it."
        )

    def _keep_open(self) -> None:
        """Reminds every router on the way, again and again."""
        self.send(_KEEP_OPEN)
        self._timer = self._clock.call_later(
            _KEEP_OPEN_SECONDS, self._keep_open
        )
