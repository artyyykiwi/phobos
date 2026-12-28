"""One voice channel of Discord on this computer."""

import asyncio
import contextlib
import itertools
import struct
import time
import types
from typing import Any, Final, Self, override

from aiohttp import web

from fake_discord import callers
from fake_discord import mls
from fake_discord import requests

SILENCE: Final = b"\xf8\xff\xfe"

_END_OF_ENCRYPTED: Final = b"\xfa\xfa"
_RTP: Final = struct.Struct(">BBHII")
_DISCOVERY: Final = struct.Struct(">HHI64sH")
# Two words of data for the header, as real clients send them.
_EXTENSION: Final = b"\xbe\xde\x00\x02"
_EXTENSION_BODY: Final = b"\x10\xff\x00\x00\x32\x01\x02\x03"


class FakeVoice(asyncio.DatagramProtocol):
    """Behaves like Discord, until you tell it not to.

    It passes every sound on to the others, and it cannot read any. When
    a client breaks a rule, leaving the `async with` block raises.

    Example:
        async with FakeVoice() as discord:
            session = voice.VoiceSession(
                endpoint=discord.url, token=discord.token, ...
            )
    """

    def __init__(self, channel_id: int = 2) -> None:
        """Every attribute can change at any time."""
        self.channel_id = channel_id
        self.url = ""
        self.token = "fake-voice-token"
        """Any other token is refused with 4004."""

        self.visits: dict[int, str | None] = {}
        """The session with which a person may come. Any other one is
        refused with 4006. Who is not in it may come with every one."""

        self.heartbeat_interval = 13.75
        """In seconds. A client that beats too late is closed with 4009."""

        self.answers_heartbeats = True
        self.is_silent = False
        """Accepts new connections, but never says or answers anything."""

        self.refusal: int | None = None
        """Answers every greeting with this close code."""

        self.lost_discoveries = 0
        """How many questions for the own address get no answer."""

        self.modes = [callers.AES, callers.XCHACHA]
        self.version = 1
        """The version of the encryption. 0 means that there is none."""

        self.first_transition = 0
        """The number of the step that makes a new group."""

        self.starts_transitions = True
        """Whether it tells the clients to use new keys."""

        self.names_speakers = True
        """Whether it tells the others who has which SSRC."""

        self.callers: list[callers.FakeCaller] = []
        """Everyone in the call. The newest is last."""

        self.sounds: list[callers.Sound] = []
        """Every sound that arrived."""

        self.problems: list[str] = []
        """What clients did wrong."""

        self.group = mls.Group(channel_id)
        self._runner: web.AppRunner | None = None
        self._transport: asyncio.DatagramTransport | None = None
        self._waiting: dict[int, set[int]] = {}
        self._steps = 0
        self._ssrcs = itertools.count(100)

    async def __aenter__(self) -> Self:
        """Listens on two free ports."""
        app = web.Application()
        app.router.add_get("/", self._answer)
        self._runner = web.AppRunner(app, shutdown_timeout=1)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", 0).start()
        self.url = f"ws://127.0.0.1:{self._runner.addresses[0][1]}"
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: self, local_addr=("127.0.0.1", 0)
        )
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Drops everyone, stops, and raises if a client broke a rule."""
        for caller in self.callers:
            caller.drop()
        if self._runner is not None:
            await self._runner.cleanup()
        if self._transport is not None:
            self._transport.close()
            await asyncio.sleep(0)
        if error is None:
            assert not self.problems, self.problems

    def find(self, user_id: int) -> callers.FakeCaller:
        """Returns the connection of one person."""
        return next(
            caller
            for caller in self.callers
            if caller.identify and caller.user_id == user_id
        )

    def heard_from(self, user_id: int) -> list[callers.Sound]:
        """Returns what one person sent."""
        return [sound for sound in self.sounds if sound.user_id == user_id]

    async def send_to_all(
        self,
        opcode: int,
        payload: object,
        *,
        but: callers.FakeCaller | None = None,
    ) -> None:
        """Sends one frame to everybody whose keys are being made."""
        for caller in list(self.callers):
            if caller is not but and caller.lock is not None:
                await caller.send(opcode, payload)

    async def start_transitions(self) -> None:
        """Tells everyone who is ready to use the new keys."""
        self.starts_transitions = True
        for number, missing in list(self._waiting.items()):
            if not missing:
                await self._start_transition(number)

    async def downgrade(self) -> None:
        """Turns the end-to-end encryption off, as for an old client."""
        self.version = 0
        await self._announce(
            callers.Opcode.PREPARE_TRANSITION, protocol_version=0
        )

    async def upgrade(self) -> None:
        """Turns the end-to-end encryption on again."""
        self.version = 1
        self.first_transition = 1000
        await self._restart_group()

    async def announce_version(self) -> int:
        """Announces a version of the encryption. The group stays.

        Returns:
            The number of the step, which everyone has to confirm.
        """
        return await self._announce(
            callers.Opcode.PREPARE_EPOCH,
            protocol_version=self.version,
            epoch=self.group.epoch,
        )

    async def name_speakers(self) -> None:
        """Tells everyone who has which SSRC."""
        for caller in self.callers:
            for speaking in caller.payloads(callers.Opcode.SPEAKING)[-1:]:
                await self._name_speaker(caller, speaking)

    def send_sound(
        self,
        caller: callers.FakeCaller,
        ssrc: int,
        sound: bytes,
        *,
        number: int = 0,
        moment: int = 0,
    ) -> None:
        """Sends a packet of sound to one client."""
        header = _RTP.pack(0x90, 0x78, number, moment, ssrc) + _EXTENSION
        assert caller.lock is not None
        body = caller.lock.close(header, _EXTENSION_BODY + sound)
        self.send_datagram(caller, header + body)

    def send_datagram(self, caller: callers.FakeCaller, raw: bytes) -> None:
        """Sends any bytes to one client."""
        assert self._transport is not None
        self._transport.sendto(raw, caller.address)

    @override
    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Answers a client that looks for its address, or passes sound on."""
        if len(data) == _DISCOVERY.size and data[:4] == b"\x00\x01\x00\x46":
            self._discover(data, addr)
            return
        for caller in self.callers:
            if caller.address != addr:
                continue
            if len(data) > _RTP.size:
                self._pass_on(caller, data)
            else:
                caller.reminders += 1

    def _discover(self, data: bytes, addr: tuple[str, int]) -> None:
        """Tells a client which address the server sees."""
        if self.lost_discoveries:
            self.lost_discoveries -= 1
            return
        ssrc = _DISCOVERY.unpack(data)[2]
        for caller in self.callers:
            if caller.ssrc == ssrc:
                caller.address = addr
                host = addr[0].encode()
                self.send_datagram(
                    caller, _DISCOVERY.pack(2, 70, ssrc, host, addr[1])
                )

    def _pass_on(self, caller: callers.FakeCaller, data: bytes) -> None:
        """Checks a packet of sound and sends it to everyone else."""
        header, body = data[: _RTP.size], data[_RTP.size :]
        first, kind, number, moment, ssrc = _RTP.unpack(header)
        try:
            assert caller.lock is not None
            assert (first, kind, ssrc) == (0x80, 0x78, caller.ssrc)
            sound = caller.lock.open(header, body)
        except Exception as error:
            self.problems.append(f"A broken packet: {error!r}")
            return
        if caller.packets:
            before, earlier = caller.packets[-1]
            steps = (number - before) % 2**16, (moment - earlier) % 2**32
            if steps != (1, 960):
                self.problems.append(f"Wrong steps between packets: {steps}")
        if not caller.has_keys:
            self.problems.append("Sound came before the keys were there.")
        if sound != SILENCE and not sound.endswith(_END_OF_ENCRYPTED):
            self.problems.append("The server can read a sound.")
        caller.packets.append((number, moment))
        self.sounds.append(
            callers.Sound(caller.user_id, time.monotonic(), sound)
        )
        for other in self.callers:
            if other is not caller and other.lock and other.address:
                self.send_sound(
                    other, ssrc, sound, number=number, moment=moment
                )

    async def _answer(self, request: web.Request) -> web.StreamResponse:
        """Serves one connection until it ends."""
        if request.query.get("v") != "8":
            self.problems.append("The client did not ask for version 8.")
        # aiohttp would close by itself. `receive` must see the code.
        socket = web.WebSocketResponse(autoclose=False)
        await socket.prepare(request)
        caller = callers.FakeCaller(request, socket, next(self._ssrcs))
        self.callers.append(caller)
        # The client or a test may cut the line at any moment.
        with contextlib.suppress(ConnectionError):
            if self.is_silent:
                while await caller.receive():
                    pass
                while caller.is_open:
                    await asyncio.sleep(0.01)  # Returning says goodbye.
            else:
                await self._serve(caller)
        if caller.identify and caller.lock is not None:
            has_spoken = bool(caller.payloads(callers.Opcode.SPEAKING))
            if caller.close_code and caller.packets and not has_spoken:
                self.problems.append("Sound came without Speaking.")
            await self._lose(caller)
        return socket

    async def _serve(self, caller: callers.FakeCaller) -> None:
        """Says HELLO, then answers until the client leaves."""
        interval = self.heartbeat_interval
        await caller.send(
            callers.Opcode.HELLO,
            {"heartbeat_interval": interval * 1000, "v": 8},
        )
        watcher = asyncio.create_task(caller.hang_up_if_late(interval))
        try:
            while frame := await caller.receive():
                await self._handle(caller, frame)
        finally:
            watcher.cancel()

    async def _handle(
        self, caller: callers.FakeCaller, frame: callers.Frame
    ) -> None:
        """Does what Discord does with one frame."""
        if frame.opcode in callers.Opcode and (
            mistake := requests.find_mistake_in_call(
                frame.opcode, frame.payload
            )
        ):
            self.problems.append(f"A wrong frame: {mistake}")
            await caller.close(4020, "Bad request")
        elif frame.opcode == callers.Opcode.HEARTBEAT:
            if self.answers_heartbeats:
                await caller.send(
                    callers.Opcode.HEARTBEAT_ACK, {"t": frame.payload["t"]}
                )
        elif frame.opcode == callers.Opcode.IDENTIFY:
            await self._greet(caller, frame.payload)
        elif frame.opcode not in callers.Opcode:
            await caller.close(4001, "Unknown opcode")
        elif not caller.identify:
            await caller.close(4003, "Not authenticated")
        elif frame.opcode == callers.Opcode.SELECT_PROTOCOL:
            await self._select(caller, frame.payload)
        elif frame.opcode == callers.Opcode.SPEAKING:
            if frame.payload["ssrc"] != caller.ssrc:
                self.problems.append("Speaking with a wrong SSRC.")
            if self.names_speakers:
                await self._name_speaker(caller, frame.payload)
        else:
            await self._handle_group(caller, frame)

    async def _handle_group(
        self, caller: callers.FakeCaller, frame: callers.Frame
    ) -> None:
        """Handles what is about the end-to-end encryption."""
        if frame.opcode == callers.Opcode.KEY_PACKAGE:
            await self._invite(caller, frame.payload)
        elif frame.opcode == callers.Opcode.COMMIT_WELCOME:
            await self._commit(caller, mls.Commit(frame.payload))
        elif frame.opcode == callers.Opcode.TRANSITION_READY:
            number = frame.payload["transition_id"]
            missing = self._waiting.get(number, set())
            missing.discard(caller.ssrc)
            if not missing and self.starts_transitions:
                await self._start_transition(number)
        # Everything else stays in `received`, where tests find it.

    async def _greet(
        self, caller: callers.FakeCaller, identify: dict[str, Any]
    ) -> None:
        """Accepts or refuses a client."""
        visit = identify.get("session_id")
        if caller.identify:
            await caller.close(4005, "Already authenticated")
        elif self.refusal is not None:
            await caller.close(self.refusal)
        elif identify["token"] != self.token:
            await caller.close(4004, "Authentication failed")
        elif self.visits.get(int(identify["user_id"]), visit) != visit:
            await caller.close(4006, "Session no longer valid")
        elif not identify.get("max_dave_protocol_version"):
            await caller.close(4017, "E2EE/DAVE protocol required")
        else:
            caller.identify = identify
            assert self._transport is not None
            host, port = self._transport.get_extra_info("sockname")
            await caller.send(
                callers.Opcode.READY,
                {
                    "ssrc": caller.ssrc,
                    "ip": host,
                    "port": port,
                    "modes": self.modes,
                },
            )

    async def _select(
        self, caller: callers.FakeCaller, selected: dict[str, Any]
    ) -> None:
        """Gives a client the key for the line and shows it the others."""
        data = selected["data"]
        if caller.lock is not None:
            await caller.close(4006, "Session no longer valid")
        elif selected["protocol"] != "udp":
            await caller.close(4012, "Unknown protocol")
        elif data["mode"] not in self.modes:
            await caller.close(4016, "Unknown encryption mode")
        elif (data["address"], data["port"]) != caller.address:
            await caller.close(4020, "Bad request")
        else:
            others = [each for each in self.callers if each.lock is not None]
            caller.lock = callers.Lock(data["mode"])
            await caller.send(
                callers.Opcode.SESSION_DESCRIPTION,
                {
                    "mode": data["mode"],
                    "secret_key": list(caller.lock.key),
                    "dave_protocol_version": self.version,
                },
            )
            await caller.send(
                callers.Opcode.EXTERNAL_SENDER, self.group.sender
            )
            if others:
                await caller.send(
                    callers.Opcode.CLIENTS_CONNECT,
                    {"user_ids": [str(each.user_id) for each in others]},
                )
            await self.send_to_all(
                callers.Opcode.CLIENTS_CONNECT,
                {"user_ids": [str(caller.user_id)]},
                but=caller,
            )
            if self.names_speakers:
                await self.name_speakers()

    async def _name_speaker(
        self, caller: callers.FakeCaller, speaking: dict[str, Any]
    ) -> None:
        """Tells the others who has this SSRC."""
        await self.send_to_all(
            callers.Opcode.SPEAKING,
            speaking | {"user_id": str(caller.user_id)},
            but=caller,
        )

    async def _invite(
        self, caller: callers.FakeCaller, key_package: bytes
    ) -> None:
        """Proposes a client as a new member."""
        user_id, group = caller.user_id, self.group
        await self._withdraw(caller)
        if not group.epoch and group.proposals:
            await caller.send(
                callers.Opcode.PROPOSALS, _append(group.proposals)
            )
        proposals: list[mls.Proposal] = []
        if user_id in group.members:  # It comes back with a new key.
            proposals.append(group.remove(user_id))
        proposals.append(group.add(user_id, key_package))
        await self._propose(proposals, but=caller)

    async def _withdraw(self, caller: callers.FakeCaller) -> None:
        """Takes back the proposals about somebody."""
        if gone := self.group.withdraw(caller.user_id):
            references = b"".join(mls.vector(each.reference) for each in gone)
            await self.send_to_all(
                callers.Opcode.PROPOSALS,
                b"\x01" + mls.vector(references),
                but=caller,
            )

    async def _restart_group(self) -> None:
        """Makes everyone start over with a new group."""
        self.group.restart()
        await self.send_to_all(
            callers.Opcode.PREPARE_EPOCH,
            {"epoch": 1, "protocol_version": 1},
        )

    async def _propose(
        self, proposals: list[mls.Proposal], *, but: callers.FakeCaller
    ) -> None:
        """Sends proposals to everyone who has to commit them."""
        for caller in list(self.callers):
            is_member = caller.lock and (
                caller.user_id in self.group.members
                if self.group.epoch
                else caller.payloads(callers.Opcode.KEY_PACKAGE)
            )
            if is_member and caller is not but:
                await caller.send(callers.Opcode.PROPOSALS, _append(proposals))

    async def _commit(
        self, caller: callers.FakeCaller, commit: mls.Commit
    ) -> None:
        """Announces the first good commit for a step."""
        is_new = not self.group.epoch
        added = self.group.accept(commit, caller.user_id)
        if added is None:
            return
        self._steps += 1
        number = self.first_transition if is_new else self._steps
        head = number.to_bytes(2)
        members = [
            each
            for each in self.callers
            if each.lock and each.user_id in self.group.members
        ]
        if number:
            self._waiting[number] = {each.ssrc for each in members}
        for member in members:
            if not number:
                member.has_keys = True
            if member.user_id in added:
                await member.send(
                    callers.Opcode.WELCOME, head + commit.welcome
                )
            else:
                await member.send(
                    callers.Opcode.ANNOUNCE_COMMIT, head + commit.message
                )

    async def _announce(
        self, opcode: callers.Opcode, **payload: object
    ) -> int:
        """Starts a step that everyone has to confirm."""
        self._steps += 1
        number = self._steps
        self._waiting[number] = {
            each.ssrc for each in self.callers if each.lock
        }
        await self.send_to_all(opcode, payload | {"transition_id": number})
        return number

    async def _start_transition(self, number: int) -> None:
        """Tells everyone to use the new keys now."""
        if self._waiting.pop(number, None) is None:
            return
        for caller in self.callers:
            if caller.lock and caller.user_id in self.group.members:
                caller.has_keys = True
        await self.send_to_all(
            callers.Opcode.EXECUTE_TRANSITION, {"transition_id": number}
        )

    async def _lose(self, caller: callers.FakeCaller) -> None:
        """Tells the others that somebody left, and changes the group."""
        self.callers.remove(caller)
        for missing in self._waiting.values():
            missing.discard(caller.ssrc)
        user_id, group = caller.user_id, self.group
        await self.send_to_all(
            callers.Opcode.CLIENT_DISCONNECT, {"user_id": str(user_id)}
        )
        await self._withdraw(caller)
        if user_id not in group.members:
            return
        if len([each for each in group.members if each is not None]) > 2:
            await self._propose([group.remove(user_id)], but=caller)
            return
        # Nobody keeps the keys of a group alone.
        await self._restart_group()
        await self.send_to_all(
            callers.Opcode.PREPARE_TRANSITION,
            {"transition_id": 0, "protocol_version": 1},
        )


def _append(proposals: list[mls.Proposal]) -> bytes:
    """Writes proposals that the clients must accept."""
    messages = b"".join(proposal.message for proposal in proposals)
    return b"\x00" + mls.vector(messages)
