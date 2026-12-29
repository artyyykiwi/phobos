"""One call, from the greeting until it is over."""

import asyncio
from collections.abc import Iterable
import contextlib
import logging
from typing import Final, NoReturn

from phobos import errors
from phobos import models
from phobos.voice import sessions
from phobos.voice import threads
from phobos.voice import views
from phobos.voice.encryption import ciphers
from phobos.voice.encryption import groups
from phobos.voice.gateway import frames
from phobos.voice.gateway import heartbeats
from phobos.voice.gateway import sockets
from phobos.voice.sound import lines
from phobos.voice.sound import packets
from phobos.voice.sound import players
from phobos.voice.sound import speakers
from phobos.voice.sound import tracks as tracks_lib

_log = logging.getLogger(__name__)

_JOIN_SECONDS: Final = 20.0

# Without these, there is no call.
_NEEDED: Final = frozenset(
    {
        frames.Opcode.HELLO,
        frames.Opcode.READY,
        frames.Opcode.SESSION_DESCRIPTION,
    }
)


class Connection:
    """Speaks Discord's protocol. It lives in the call's thread."""

    def __init__(
        self,
        socket: sockets.Socket,
        session: sessions.VoiceSession,
        *,
        tracks: asyncio.Queue[tracks_lib.Track],
        view: views.CallView,
        user: threads.Loop,
    ) -> None:
        """Joins the parts. Nothing happens before `run`.

        Args:
            socket: An open socket on which nobody has spoken yet.
            session: Which call it is.
            tracks: What to play.
            view: Shows the user what happens. Only the user's loop may
                touch it.
            user: The user's loop.
        """
        self._socket = socket
        self._session = session
        self._tracks = tracks
        self._view = view
        self._user = user

        loop = asyncio.get_running_loop()
        self._hello: asyncio.Future[frames.Hello] = loop.create_future()
        self._ready: asyncio.Future[frames.Ready] = loop.create_future()
        self._description: asyncio.Future[frames.SessionDescription] = (
            loop.create_future()
        )
        self._sequence = -1
        self._heartbeat = heartbeats.Heartbeat(self._beat)
        self._beat_at = 0.0

        self._packer: packets.Packer | None = None
        self._members = frozenset[models.Snowflake]()
        self._speakers = speakers.Speakers()
        self._group = groups.Group(
            user_id=session.user_id, channel_id=session.channel_id
        )
        self._keys = asyncio.Event()

    async def run(self) -> NoReturn:
        """Works until the call is over, and raises why.

        Raises:
            errors.VoiceClosedError: The usual end.
        """
        # Not a `TaskGroup`: on Python 3.12 it can forget a cancel that
        # arrives while a job fails, and leaving would wait forever.
        jobs = [
            asyncio.create_task(job)
            for job in (self._read(), self._keep_alive(), self._talk())
        ]
        try:
            ended, _ = await asyncio.wait(
                jobs, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
        # When several jobs end at once, only the reader knows the code.
        next(job for job in jobs if job in ended).result()

    async def _read(self) -> NoReturn:
        """Handles everything that Discord sends."""
        while True:
            message = await self._socket.receive()
            try:
                frame = frames.decode(message)
            except errors.DecodeError as error:
                raise _unreadable(error) from error
            if frame.sequence is not None:
                self._sequence = frame.sequence
            try:
                await self._handle(frame)
            except errors.DecodeError as error:
                if frame.opcode in _NEEDED:
                    raise _unreadable(error) from error
                # The text names the field, and never shows its value.
                _log.error(
                    "Channel %d: Skipped a frame. %s",
                    self._session.channel_id,
                    error,
                )

    async def _keep_alive(self) -> NoReturn:
        """Beats as often as HELLO says."""
        hello = await self._hello
        await self._heartbeat.run(hello.heartbeat_interval / 1000)
        raise errors.VoiceClosedError("Discord did not answer a heartbeat.")

    async def _talk(self) -> NoReturn:
        """Joins the call, then plays what the user wants."""
        try:
            async with asyncio.timeout(_JOIN_SECONDS) as limit:
                await self._identify()
                ready = await self._ready
                line = await lines.Line.open(
                    ready.ip, ready.port, self._listen
                )
                with contextlib.closing(line):
                    await self._join(line, ready)
                    limit.reschedule(None)
                    await self._play(line, ready.ssrc)
        except TimeoutError:
            raise errors.VoiceClosedError(
                f"Joining took longer than {_JOIN_SECONDS} seconds."
            ) from None

    async def _identify(self) -> None:
        """Says who we are."""
        session = self._session
        await self._send(
            frames.Identify(
                server_id=session.guild_id,
                user_id=session.user_id,
                session_id=session.session_id,
                token=session.token,
                max_dave_protocol_version=groups.NEWEST_VERSION,
            )
        )

    async def _join(self, line: lines.Line, ready: frames.Ready) -> None:
        """Agrees with Discord how the sound travels."""
        mode = ciphers.choose(ready.modes)
        host, port = await line.discover(ready.ssrc)
        address = frames.Address(address=host, port=port, mode=mode)
        await self._send(frames.SelectProtocol(data=address))
        description = await self._description
        cipher = ciphers.Cipher(mode, description.secret_key.raw)
        self._packer = packets.Packer(ready.ssrc, cipher)
        _log.info("Joined the call in channel %d", self._session.channel_id)

    async def _play(self, line: lines.Line, ssrc: int) -> NoReturn:
        """Sends the user's sound."""

        def send(frame: bytes) -> None:
            # This is the only place where sound leaves.
            if self._group.can_encrypt and self._packer is not None:
                sound = self._group.encrypt(frame)
                line.send(self._packer.pack(sound))

        async def speak(is_on: bool) -> None:
            await self._send(frames.Speaking(speaking=int(is_on), ssrc=ssrc))

        player = players.TrackPlayer(
            self._tracks, keys=self._keys, send=send, speak=speak
        )
        await player.run()

    async def _send(self, *commands: frames.Command) -> None:
        """Sends commands, one after another."""
        for command in commands:
            await self._socket.send(frames.encode(command))

    async def _beat(self) -> None:
        """Sends one beat."""
        self._beat_at = asyncio.get_running_loop().time()
        nonce = int(self._beat_at * 1000)
        await self._send(
            frames.Heartbeat(nonce=nonce, sequence=self._sequence)
        )

    async def _handle(self, frame: frames.Frame) -> None:
        """Does what Discord asks."""
        raw = frame.payload
        if frame.opcode == frames.Opcode.HELLO:
            _answer(self._hello, models.decode(raw, frames.Hello))
        elif frame.opcode == frames.Opcode.READY:
            _answer(self._ready, models.decode(raw, frames.Ready))
        elif frame.opcode == frames.Opcode.SESSION_DESCRIPTION:
            description = models.decode(raw, frames.SessionDescription)
            _answer(self._description, description)
            version = description.dave_protocol_version
            await self._send(*self._group.start(version))
        elif frame.opcode == frames.Opcode.HEARTBEAT_ACK:
            self._heartbeat.answer()
            _log.debug(
                "Channel %d: Discord answered a heartbeat after %.0f ms",
                self._session.channel_id,
                (asyncio.get_running_loop().time() - self._beat_at) * 1000,
            )
        elif frame.opcode == frames.Opcode.SPEAKING:
            speaker = models.decode(raw, frames.SpeakerUpdate)
            if speaker.user_id is not None:
                self._name(speaker.ssrc, speaker.user_id)
        elif frame.opcode == frames.Opcode.CLIENTS_CONNECT:
            people = models.decode(raw, frames.ClientsConnect)
            self._count(self._members.union(people.user_ids))
        elif frame.opcode == frames.Opcode.CLIENT_DISCONNECT:
            person = models.decode(raw, frames.ClientDisconnect)
            self._speakers.forget(person.user_id)
            self._count(self._members - {person.user_id})
        else:
            await self._send(*self._group.handle(frame, self._members))
            self._look_at_keys()

    def _look_at_keys(self) -> None:
        """Notes whether the bot can send sound, and tells the user."""
        can_encrypt = self._group.can_encrypt
        if can_encrypt:
            self._keys.set()
        else:
            self._keys.clear()
        self._user.call(
            self._view.show_encryption, can_encrypt, self._group.privacy_code
        )

    def _count(self, members: Iterable[models.Snowflake]) -> None:
        """Notes who is in the call, besides the bot."""
        self._members = frozenset(members) - {self._session.user_id}
        self._user.call(self._view.show_members, self._members)

    def _listen(self, raw: bytes) -> None:
        """Hears a packet from the line."""
        received = self._packer and self._packer.unpack(raw)
        if received:
            user_id = self._speakers.find(received)
            if user_id is not None:
                self._pass_on(user_id, received)

    def _name(self, ssrc: int, user_id: models.Snowflake) -> None:
        """Learns who speaks, and passes on what waited for that."""
        for received in self._speakers.name(ssrc, user_id):
            self._pass_on(user_id, received)

    def _pass_on(
        self, user_id: models.Snowflake, received: packets.Received
    ) -> None:
        """Gives a sound to the user, if the bot has the key for it."""
        opus = self._group.decrypt(user_id, received.sound)
        if opus is not None:
            packet = packets.Packet(
                user_id=user_id,
                opus=opus,
                number=received.number,
                moment=received.moment,
            )
            self._user.call(self._view.show_packet, packet)


def _answer[T](waiting: asyncio.Future[T], value: T) -> None:
    """Gives a value to whoever waits. A second one changes nothing."""
    if not waiting.done():
        waiting.set_result(value)


def _unreadable(error: errors.DecodeError) -> errors.VoiceClosedError:
    """Explains why the call cannot go on."""
    return errors.VoiceClosedError(
        f"Discord sent something unreadable. {error}."
    )
