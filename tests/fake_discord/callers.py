"""One client in a fake call, seen from Discord's side."""

import asyncio
import contextlib
import enum
import os
from typing import Any, Final

import aiohttp
from aiohttp import web
from cryptography.hazmat.primitives.ciphers import aead
import msgspec
import nacl.secret

from fake_discord import waiting

AES: Final = "aead_aes256_gcm_rtpsize"
XCHACHA: Final = "aead_xchacha20_poly1305_rtpsize"


class Opcode(enum.IntEnum):
    """What a frame is for."""

    IDENTIFY = 0
    SELECT_PROTOCOL = 1
    READY = 2
    HEARTBEAT = 3
    SESSION_DESCRIPTION = 4
    SPEAKING = 5
    HEARTBEAT_ACK = 6
    RESUME = 7
    HELLO = 8
    RESUMED = 9
    CLIENTS_CONNECT = 11
    CLIENT_DISCONNECT = 13
    MEDIA_SINK_WANTS = 15
    PREPARE_TRANSITION = 21
    EXECUTE_TRANSITION = 22
    TRANSITION_READY = 23
    PREPARE_EPOCH = 24
    EXTERNAL_SENDER = 25
    KEY_PACKAGE = 26
    PROPOSALS = 27
    COMMIT_WELCOME = 28
    ANNOUNCE_COMMIT = 29
    WELCOME = 30
    INVALID_COMMIT_WELCOME = 31


_WITHOUT_NUMBER: Final = frozenset(
    {Opcode.HELLO, Opcode.READY, Opcode.HEARTBEAT_ACK}
)


class Frame(msgspec.Struct, frozen=True):
    """What a client sent. The payload of a binary frame is bytes."""

    opcode: int = msgspec.field(name="op")
    payload: Any = msgspec.field(default=None, name="d")


class Sound(msgspec.Struct, frozen=True):
    """One packet of sound, as far as the server can read it."""

    user_id: int
    at: float
    """When it arrived, on the clock of `time.monotonic`."""

    payload: bytes
    """Only the people in the call can read this."""


class Lock:
    """Encrypts the line between the server and one client."""

    def __init__(self, mode: str) -> None:
        """Makes a new key."""
        self.key = os.urandom(32)
        self._sent = 0
        self._seen = set[bytes]()
        self._aes = aead.AESGCM(self.key) if mode == AES else None
        self._chacha = nacl.secret.Aead(self.key)

    def close(self, header: bytes, sound: bytes) -> bytes:
        """Encrypts something for the client."""
        number = self._sent.to_bytes(4)
        self._sent += 1
        if self._aes:
            nonce = number.ljust(12, b"\0")
            return self._aes.encrypt(nonce, sound, header) + number
        nonce = number.ljust(24, b"\0")
        return self._chacha.encrypt(sound, header, nonce).ciphertext + number

    def open(self, header: bytes, body: bytes) -> bytes:
        """Decrypts something from the client."""
        locked, number = body[:-4], body[-4:]
        if number in self._seen:
            raise ValueError("The client used a nonce twice.")
        self._seen.add(number)
        if self._aes:
            return self._aes.decrypt(number.ljust(12, b"\0"), locked, header)
        return self._chacha.decrypt(locked, header, number.ljust(24, b"\0"))


class FakeCaller:
    """One connection, seen from Discord's side."""

    def __init__(
        self, request: web.Request, socket: web.WebSocketResponse, ssrc: int
    ) -> None:
        """Wraps an open socket."""
        self.ssrc = ssrc
        self.received: list[Frame] = []
        self.close_code: int | None = None
        """The code that the client sent. `None` if it sent none."""

        self.identify: dict[str, Any] = {}
        self.address: tuple[str, int] | None = None
        """Where its sound comes from and goes to."""

        self.lock: Lock | None = None
        self.has_keys = False
        """Whether it was told to use the keys of the group."""

        self.sequence = -1
        """The number of the newest frame that has one."""

        self.packets: list[tuple[int, int]] = []
        """The number and the time of every packet of sound."""

        self.reminders = 0
        """How many packets came that only keep the line open."""

        self._request = request
        self._socket = socket

    @property
    def user_id(self) -> int:
        """Who it is."""
        return int(self.identify["user_id"])

    @property
    def is_open(self) -> bool:
        """Whether both sides still can talk."""
        transport = self._request.transport
        return transport is not None and not transport.is_closing()

    def payloads(self, opcode: Opcode) -> list[Any]:
        """Returns what came with every frame of this kind."""
        return [
            frame.payload for frame in self.received if frame.opcode == opcode
        ]

    async def send(self, opcode: int, payload: object = None) -> None:
        """Sends one frame. Bytes go into a binary one."""
        with contextlib.suppress(ConnectionError):  # It may leave now.
            if isinstance(payload, bytes):
                self.sequence += 1
                head = self.sequence.to_bytes(2) + opcode.to_bytes(1)
                await self._socket.send_bytes(head + payload)
                return
            frame: dict[str, object] = {"op": opcode, "d": payload}
            if opcode not in _WITHOUT_NUMBER:
                self.sequence += 1
                frame["seq"] = self.sequence
            await self.send_text(msgspec.json.encode(frame).decode())

    async def send_text(self, text: str) -> None:
        """Sends any text, also a broken one."""
        await self._socket.send_str(text)

    async def close(self, code: int, reason: str = "") -> None:
        """Closes with a code. The client's answer is in `close_code`."""
        await self._socket.send_frame(
            code.to_bytes(2) + reason.encode(), aiohttp.WSMsgType.CLOSE
        )

    def drop(self) -> None:
        """Cuts the line without a word."""
        if self._request.transport is not None:
            self._request.transport.abort()

    async def receive(self) -> Frame | None:
        """Waits for the next frame, or for the end."""
        message = await self._socket.receive()
        if message.type is aiohttp.WSMsgType.CLOSE:
            self.close_code = message.data
        if message.type is aiohttp.WSMsgType.TEXT:
            frame = msgspec.json.decode(message.data, type=Frame)
        elif message.type is aiohttp.WSMsgType.BINARY:
            frame = Frame(message.data[0], message.data[1:])
        else:
            return None
        self.received.append(frame)
        return frame

    async def hang_up_if_late(self, interval: float) -> None:
        """Closes after one and a half intervals without a heartbeat."""
        beats = steps = 0
        while steps < 15:
            await asyncio.sleep(interval / 10 + waiting.TICK)
            before, beats = beats, len(self.payloads(Opcode.HEARTBEAT))
            steps = steps + 1 if beats == before else 0
        with contextlib.suppress(ConnectionError):
            await self.close(4009, "Session timeout")
