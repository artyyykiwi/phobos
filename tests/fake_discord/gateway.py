"""Discord's gateway on this computer."""

import asyncio
import collections
import contextlib
import enum
import types
from typing import Any, Final, Self
import zlib

import aiohttp
from aiohttp import web
import msgspec

from fake_discord import channels
from fake_discord import requests
from fake_discord import waiting

_MOST_BYTES: Final = 4096
_MOST_FRAMES: Final = 120
_SECONDS: Final = 60.0
_MOST_PEOPLE: Final = 1000


class Opcode(enum.IntEnum):
    """What a frame is for."""

    DISPATCH = 0
    HEARTBEAT = 1
    IDENTIFY = 2
    UPDATE_PRESENCE = 3
    UPDATE_VOICE_STATE = 4
    RESUME = 6
    RECONNECT = 7
    REQUEST_GUILD_MEMBERS = 8
    INVALID_SESSION = 9
    HELLO = 10
    HEARTBEAT_ACK = 11
    REQUEST_SOUNDBOARD_SOUNDS = 31
    REQUEST_CHANNEL_INFO = 43


class Frame(msgspec.Struct, frozen=True):
    """What a client sent."""

    opcode: int = msgspec.field(name="op")
    payload: Any = msgspec.field(default=None, name="d")


class _DeadEnd(asyncio.Protocol):
    """Takes what arrives, and shows it to nobody."""

    def __init__(self, before: asyncio.Protocol) -> None:
        self._before = before
        self._data = bytearray()

    def data_received(self, data: bytes) -> None:
        self._data += data

    def count(self) -> int:
        """Returns how many whole frames came. Phobos sends short ones."""
        count = start = 0
        while len(self._data) >= start + 4:
            size = self._data[start + 1] & 0x7F
            if size == 126:
                size = 2 + int.from_bytes(self._data[start + 2 : start + 4])
            start += 6 + size  # Two bytes, and four that hide the text.
            count += start <= len(self._data)
        return count

    def connection_lost(self, error: Exception | None) -> None:
        self._before.connection_lost(error)


class FakeConnection:
    """One connection, seen from Discord's side."""

    def __init__(
        self,
        request: web.Request,
        socket: web.WebSocketResponse,
        *,
        piece_size: int | None,
    ) -> None:
        """Wraps an open socket.

        Args:
            request: The request that opened the socket.
            socket: The socket.
            piece_size: Cuts compressed messages into pieces of so many
                bytes. `None` sends them whole.
        """
        self.path = request.path
        self.query = dict(request.query)
        self.opened_at = asyncio.get_running_loop().time()
        self._dead_end: _DeadEnd | None = None
        self.received: list[Frame] = []
        self.close_code: int | None = None
        """The code that the client sent. `None` if it sent none."""

        self.has_hung_up = False
        """Whether Discord closed first. The client's code is an answer."""

        self._request = request
        self._socket = socket
        self._times = collections.deque[float](maxlen=_MOST_FRAMES)
        self._piece_size = piece_size
        self._packer = (
            zlib.compressobj()
            if self.query.get("compress") == "zlib-stream"
            else None
        )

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

    async def send(
        self,
        opcode: int,
        payload: object = None,
        *,
        sequence: int | None = None,
        name: str | None = None,
    ) -> None:
        """Sends one frame."""
        await self.send_text(
            msgspec.json.encode(
                {"op": opcode, "d": payload, "s": sequence, "t": name}
            )
        )

    async def send_text(self, text: bytes) -> None:
        """Sends any text, packed if the client asked for that."""
        if self._packer is None:
            await self._socket.send_str(text.decode())
            return
        packed = self._packer.compress(text)
        packed += self._packer.flush(zlib.Z_SYNC_FLUSH)
        size = self._piece_size or len(packed)
        for start in range(0, len(packed), size):
            await self.send_bytes(packed[start : start + size])

    async def send_bytes(self, raw: bytes) -> None:
        """Sends bytes as they are, also broken ones."""
        await self._socket.send_bytes(raw)

    async def close(self, code: int, reason: str = "") -> None:
        """Closes with a code. The client's answer is in `close_code`."""
        self.has_hung_up = True
        # Not `socket.close`, because that would not read the answer.
        await self._socket.send_frame(
            code.to_bytes(2) + reason.encode(), aiohttp.WSMsgType.CLOSE
        )

    @property
    def unread(self) -> int:
        """How many frames came after `stop_reading`."""
        return 0 if self._dead_end is None else self._dead_end.count()

    def stop_reading(self) -> None:
        """Makes the line dead, and the client does not know it yet."""
        assert self._request.transport is not None
        self._dead_end = _DeadEnd(self._request.protocol)
        self._request.transport.set_protocol(self._dead_end)

    def drop(self) -> None:
        """Cuts the line without a word."""
        if self._request.transport is not None:
            self._request.transport.abort()

    async def receive(self) -> Frame | None:
        """Waits for the next good frame, or for the end."""
        while True:
            message = await self._socket.receive()
            if message.type is aiohttp.WSMsgType.CLOSE:
                self.close_code = message.data
            if message.type is not aiohttp.WSMsgType.TEXT:
                return None
            try:
                frame = msgspec.json.decode(message.data, type=Frame)
            except msgspec.DecodeError:
                await self.close(4002, "Decode error")
                continue
            self.received.append(frame)
            if len(message.data.encode()) > _MOST_BYTES:
                await self.close(4002, "Decode error")
            elif self._is_too_fast(frame):
                await self.close(4008, "Rate limited")
            else:
                return frame

    async def hang_up_if_late(self, interval: float) -> None:
        """Closes after one and a half intervals without a heartbeat.

        It counts short steps, not time, because a test may block the
        event loop that both sides share.
        """
        beats = steps = 0
        while steps < 15:
            await asyncio.sleep(interval / 10 + waiting.TICK)
            before, beats = beats, len(self.payloads(Opcode.HEARTBEAT))
            steps = steps + 1 if beats == before else 0
        with contextlib.suppress(ConnectionError):
            await self.close(4000, "Heartbeat missed")

    def _is_too_fast(self, frame: Frame) -> bool:
        """Counts frames, but not heartbeats: tests send many."""
        if frame.opcode == Opcode.HEARTBEAT:
            return False
        now = asyncio.get_running_loop().time()
        is_full = len(self._times) == _MOST_FRAMES
        is_too_fast = is_full and now - self._times[0] < _SECONDS
        self._times.append(now)
        return is_too_fast


class FakeSession:
    """What Discord remembers, also while the client is away."""

    def __init__(self, name: str, identify: dict[str, Any]) -> None:
        """Starts with no events."""
        self.name = name
        self.identify = identify
        self.shard: tuple[int, int] = tuple(identify.get("shard", (0, 1)))
        """The number of the connection, and how many there are."""

        self.started_at = asyncio.get_running_loop().time()
        self.is_over = False
        """Discord refuses to resume a session that is over."""

        self.connection: FakeConnection | None = None
        self._events: list[tuple[str, object]] = []

    @property
    def sequence(self) -> int:
        """The number of the newest event."""
        return len(self._events)

    async def send(self, name: str, data: object = None) -> None:
        """Sends an event, now or as soon as the client resumes."""
        self._events.append((name, data))
        if self.connection is not None and self.connection.is_open:
            await self._send(self.connection, self.sequence)

    async def resume(self, connection: FakeConnection, seen: int) -> None:
        """Sends everything that the client has not seen."""
        while seen < self.sequence:
            seen += 1
            await self._send(connection, seen)
        self.connection = connection
        await self.send("RESUMED")

    async def _send(self, connection: FakeConnection, number: int) -> None:
        """Sends one of the events."""
        name, data = self._events[number - 1]
        await connection.send(
            Opcode.DISPATCH, data, sequence=number, name=name
        )


class FakeGateway:
    """Behaves like Discord, until you tell it not to.

    Example:
        async with FakeGateway() as discord:
            async with GatewayClient(
                discord.token, intents=wanted, url=discord.url
            ) as client:
                await discord.send("MESSAGE_CREATE", {...})
                discord.connection.drop()
    """

    def __init__(self) -> None:
        """Every attribute can change at any time."""
        self.url = ""
        self.token = "fake-token"
        """Any other token is refused with 4004."""

        self.heartbeat_interval = 45.0
        """In seconds. A client that beats too late is closed with 4000."""

        self.answers_heartbeats = True
        self.is_silent = False
        """Accepts new connections, but never says or answers anything."""

        self.piece_size: int | None = None
        """Cuts compressed messages into pieces of so many bytes."""

        self.refusal: int | None = None
        """Answers every greeting with this close code."""

        self.refusals: dict[int, int] = {}
        """A close code for each shard that may not start."""

        self.max_concurrency: int | None = None
        """How many shards may start at once. A greeting that comes too
        early is refused with INVALID_SESSION. `None` allows any number."""

        self.start_pause = 5.0
        """The seconds between two starts that Discord counts together."""

        self.ready: dict[str, object] = {}
        """Fields of READY that replace the usual ones."""

        self.people: dict[int, list[dict[str, Any]]] = {}
        """The members of each server that answers a question for all of
        them. The others stay silent."""

        self.people_pause = 30.0
        """The seconds between two such questions about one server."""
        self.voice: channels.FakeChannels | None = None
        """Answers a bot that wants into a voice channel. Without it,
        Discord says nothing, as for a channel that is full."""

        self.connections: list[FakeConnection] = []
        """Every connection, also the closed ones. The newest is last."""

        self.sessions: list[FakeSession] = []
        """Every session that started. The newest is last."""

        self.refused_starts = 0
        """How many greetings came too early."""

        self._asked_at: dict[int, float] = {}
        self._runner: web.AppRunner | None = None

    @property
    def connection(self) -> FakeConnection:
        """The newest connection."""
        return self.connections[-1]

    @property
    def session(self) -> FakeSession:
        """The newest session."""
        return self.sessions[-1]

    async def __aenter__(self) -> Self:
        """Listens on a free port."""
        app = web.Application()
        app.router.add_get("/{path:.*}", self._answer)
        self._runner = web.AppRunner(app, shutdown_timeout=1)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", 0).start()
        self.url = f"ws://127.0.0.1:{self._runner.addresses[0][1]}"
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Drops everyone and stops."""
        for connection in self.connections:
            connection.drop()
        if self._runner is not None:
            await self._runner.cleanup()

    async def send(self, name: str, data: object = None) -> None:
        """Sends an event to the newest session. Waits for the first."""
        await waiting.until(lambda: self.sessions)
        await self.session.send(name, data)

    def find_session(self, number: int) -> FakeSession:
        """Returns the newest session of one shard."""
        return next(
            session
            for session in reversed(self.sessions)
            if session.shard[0] == number
        )

    async def _answer(self, request: web.Request) -> web.StreamResponse:
        """Serves one connection until it ends."""
        # aiohttp would close by itself. `receive` must see the code.
        socket = web.WebSocketResponse(autoclose=False)
        await socket.prepare(request)
        connection = FakeConnection(
            request, socket, piece_size=self.piece_size
        )
        self.connections.append(connection)
        # The client or a test may cut the line at any moment.
        with contextlib.suppress(ConnectionError):
            if self.is_silent:
                await self._ignore(connection)
            else:
                await self._serve(connection)
        if (
            connection.close_code in {1000, 1001}
            and not connection.has_hung_up
        ):
            for session in self.sessions:
                if session.connection is connection:
                    session.is_over = True
        return socket

    async def _ignore(self, connection: FakeConnection) -> None:
        """Listens, but says nothing until the line is cut."""
        while await connection.receive():
            pass
        while connection.is_open:
            await asyncio.sleep(0.01)  # Returning would say goodbye.

    async def _serve(self, connection: FakeConnection) -> None:
        """Says HELLO, then answers until the client leaves."""
        interval = self.heartbeat_interval
        await connection.send(
            Opcode.HELLO, {"heartbeat_interval": round(interval * 1000)}
        )
        watcher = asyncio.create_task(connection.hang_up_if_late(interval))
        try:
            while frame := await connection.receive():
                await self._handle(connection, frame)
        finally:
            watcher.cancel()

    async def _handle(self, connection: FakeConnection, frame: Frame) -> None:
        """Does what Discord does with one frame."""
        session = next(
            (each for each in self.sessions if each.connection is connection),
            None,
        )
        if frame.opcode == Opcode.HEARTBEAT:
            if self.answers_heartbeats:
                await connection.send(Opcode.HEARTBEAT_ACK)
        elif frame.opcode in (Opcode.IDENTIFY, Opcode.RESUME):
            if session is not None:
                await connection.close(4005, "Already authenticated")
            else:
                await self._greet(connection, frame)
        elif frame.opcode not in Opcode:
            await connection.close(4001, "Unknown opcode")
        elif session is None:
            await connection.close(4003, "Not authenticated")
        elif mistake := requests.find_mistake(
            frame.opcode, frame.payload, session.identify.get("intents", 0)
        ):
            await connection.close(4002, mistake)
        else:
            await self._answer_request(session, frame)

    async def _greet(self, connection: FakeConnection, frame: Frame) -> None:
        """Starts a session, goes on with one, or refuses to."""
        if self.refusal is not None:
            await connection.close(self.refusal)
        elif frame.payload["token"] != self.token:
            await connection.close(4004, "Authentication failed")
        elif mistake := requests.find_mistake(frame.opcode, frame.payload, 0):
            await connection.close(4002, mistake)
        elif frame.opcode == Opcode.IDENTIFY:
            await self._start(connection, frame.payload)
        else:
            await self._resume(connection, frame.payload)

    async def _answer_request(
        self, session: FakeSession, frame: Frame
    ) -> None:
        """Answers a good frame. It stays in `received` for the tests."""
        if frame.opcode == Opcode.REQUEST_GUILD_MEMBERS:
            await self._send_people(session, frame.payload)
        elif frame.opcode == Opcode.UPDATE_VOICE_STATE and self.voice:
            await self.voice.answer(session, frame.payload)

    async def _send_people(
        self, session: FakeSession, request: dict[str, Any]
    ) -> None:
        """Answers a question for everybody in a server."""
        guild_id = int(request["guild_id"])
        if request.get("query") != "" or guild_id not in self.people:
            return
        about = {
            key: request[key]
            for key in ("guild_id", "nonce")
            if key in request
        }
        now = asyncio.get_running_loop().time()
        wait = self._asked_at.get(guild_id, -1e9) + self.people_pause - now
        if wait > 0:
            await session.send(
                "RATE_LIMITED",
                {"opcode": 8, "retry_after": wait, "meta": about},
            )
            return
        self._asked_at[guild_id] = now
        everybody = self.people[guild_id]
        count = max(1, -(-len(everybody) // _MOST_PEOPLE))
        for index in range(count):
            some = everybody[index * _MOST_PEOPLE :][:_MOST_PEOPLE]
            place = {"chunk_index": index, "chunk_count": count}
            await session.send(
                "GUILD_MEMBERS_CHUNK", about | place | {"members": some}
            )

    async def _start(
        self, connection: FakeConnection, identify: dict[str, Any]
    ) -> None:
        """Starts a session, or refuses it."""
        session = FakeSession(f"session-{len(self.sessions)}", identify)
        if session.shard[0] in self.refusals:
            await connection.close(self.refusals[session.shard[0]])
            return
        if self._is_too_early(session):
            self.refused_starts += 1
            await connection.send(Opcode.INVALID_SESSION, False)
            return
        session.connection = connection
        self.sessions.append(session)
        ready: dict[str, object] = {
            "v": 10,
            "user": {"id": "1", "username": "bot"},
            "guilds": [],
            "session_id": session.name,
            "resume_gateway_url": f"{self.url}/resume",
            "application": {"id": "9", "flags": 0},
        }
        if "shard" in identify:
            ready["shard"] = identify["shard"]
        await session.send("READY", ready | self.ready)

    def _is_too_early(self, session: FakeSession) -> bool:
        """Compares it with the starts that Discord counts with it."""
        most = self.max_concurrency
        return most is not None and any(
            other.shard[0] % most == session.shard[0] % most
            and session.started_at - other.started_at < self.start_pause
            for other in self.sessions
        )

    async def _resume(
        self, connection: FakeConnection, resume: dict[str, Any]
    ) -> None:
        """Continues a session, if there is one."""
        for session in self.sessions:
            if session.name == resume["session_id"] and not session.is_over:
                if resume["seq"] > session.sequence:
                    await connection.close(4007, "Invalid seq")
                else:
                    await session.resume(connection, resume["seq"])
                return
        await connection.send(Opcode.INVALID_SESSION, False)
