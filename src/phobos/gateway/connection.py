"""One connection, from HELLO until it is lost."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
import math
import random
from typing import Final, NoReturn

from phobos import errors
from phobos import events
from phobos import models
from phobos.gateway import frames
from phobos.gateway import heartbeats
from phobos.gateway import limits
from phobos.gateway import queues
from phobos.gateway import session as session_lib
from phobos.gateway import sockets

_log = logging.getLogger(__name__)

_HELLO_SECONDS: Final = 20.0

# After 1000, Discord ends the session and shows the bot as offline.
# After any other code, the session waits for a RESUME.
_GOODBYE: Final = 1000
_BACK_SOON: Final = 4000

# Without a readable answer to its greeting, the client cannot go on.
_ANSWERS: Final = frozenset(
    {events.name_of(events.Ready), events.name_of(events.Resumed)}
)


class Connection:
    """Speaks Discord's protocol over one socket."""

    def __init__(
        self,
        socket: sockets.Socket,
        session: session_lib.Session,
        *,
        inbox: queues.Inbox,
        outbox: queues.Outbox,
        before_identify: Callable[[], Awaitable[object]] | None,
        rest: models.ModelCalls | None,
    ) -> None:
        """Joins the parts. Nothing happens before `run`.

        Args:
            socket: An open socket on which nobody has spoken yet.
            session: What is left from earlier connections.
            inbox: Takes the events.
            outbox: What to send once Discord has accepted the client.
            before_identify: Awaited before a new session starts.
            rest: What the objects in the events use to act.
        """
        self._socket = socket
        self._session = session
        self._inbox = inbox
        self._outbox = outbox
        self._before_identify = before_identify
        self._rest = rest
        self._clock = asyncio.get_running_loop()
        self._limiter = limits.SendLimiter()
        self._heartbeat = heartbeats.Heartbeat(self._beat)
        self._beat_at: float | None = None
        self._goodbyes: tuple[frames.UpdateVoiceState, ...] = ()
        self._interval = 0.0
        self._greeted = asyncio.Event()
        self._accepted = asyncio.Event()
        self._accepted_at: float | None = None

        self.latency = math.nan
        """The seconds that the last answer to a heartbeat took."""

    @property
    def is_accepted(self) -> bool:
        """Whether Discord listens, and the line is not lost."""
        return self._accepted.is_set()

    async def run(self) -> sockets.LostError:
        """Works until the connection is lost, and returns why."""
        # Not a `TaskGroup`: on Python 3.12 it can forget a cancel that
        # arrives while a job fails, and leaving would wait forever.
        jobs = [
            asyncio.create_task(job)
            for job in (self._read(), self._keep_alive(), self._speak())
        ]
        ended: set[asyncio.Task[NoReturn]] = set()
        code = _GOODBYE
        try:
            ended, _ = await asyncio.wait(
                jobs, return_when=asyncio.FIRST_COMPLETED
            )
            code = _BACK_SOON
        finally:
            self._accepted.clear()
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            # This is the only place that chooses a close code.
            await self._socket.close(code)
        # When several jobs end at once, only the reader knows the code.
        lost = _reason_of(next(job for job in jobs if job in ended))
        if self._accepted_at is not None:
            lost.lived = self._clock.time() - self._accepted_at
        return lost

    async def _read(self) -> NoReturn:
        """Handles everything that Discord sends."""
        while True:
            raw = await self._socket.receive()
            try:
                await self._handle(models.decode(raw, frames.Frame))
            except errors.DecodeError as error:
                raise sockets.LostError(
                    f"Discord sent something unreadable. {error}."
                ) from error

    async def _keep_alive(self) -> NoReturn:
        """Beats as often as HELLO says."""
        try:
            async with asyncio.timeout(_HELLO_SECONDS):
                await self._greeted.wait()
        except TimeoutError:
            raise sockets.LostError(
                f"Discord did not say HELLO within {_HELLO_SECONDS} seconds."
            ) from None
        await self._heartbeat.run(self._interval)
        raise sockets.LostError("Discord did not answer a heartbeat.")

    async def _speak(self) -> NoReturn:
        """Greets Discord, then sends what the user asks for."""
        await self._greeted.wait()
        greeting = self._session.greeting
        if self._before_identify and isinstance(greeting, frames.Identify):
            await self._before_identify()
        await self._send(frames.encode(greeting))
        await self._accepted.wait()
        presence = self._session.presence
        if presence and isinstance(greeting, frames.Resume):
            # The newest one may have gone into the old line when it was
            # already dead. Then Discord still shows the one before.
            self._outbox.put(frames.encode(presence), opcode=presence.opcode)
        for goodbye in self._session.goodbyes:
            self._outbox.put(frames.encode(goodbye), opcode=goodbye.opcode)
        while True:
            raw = await self._outbox.next(self._limiter)
            await self._send(raw)
            self._outbox.remove(raw)

    async def _send(self, raw: bytes) -> None:
        """Sends a frame, and counts it."""
        self._limiter.count(self._clock.time())
        await self._socket.send(raw)

    async def _beat(self) -> None:
        """Sends one beat past the limit, which has places for them."""
        if self._beat_at is None:
            # Discord may ask for one more, before it has answered. The
            # next answer belongs to the first one.
            self._beat_at = self._clock.time()
            # Its answer proves that all before it has arrived.
            if not self._outbox.has_voice:
                self._goodbyes = self._session.goodbyes
        await self._socket.send(
            frames.encode_heartbeat(self._session.sequence)
        )

    async def _handle(self, frame: frames.Frame) -> None:
        """Does what Discord asks."""
        if frame.opcode == frames.Opcode.DISPATCH:
            self._dispatch(frame)
        elif frame.opcode == frames.Opcode.HEARTBEAT:
            await self._beat()
        elif frame.opcode == frames.Opcode.HEARTBEAT_ACK:
            self._heartbeat.answer()
            self._measure()
        elif frame.opcode == frames.Opcode.HELLO:
            hello = models.decode(frame.payload, frames.Hello)
            self._interval = hello.heartbeat_interval / 1000
            self._greeted.set()
        elif frame.opcode == frames.Opcode.RECONNECT:
            raise sockets.LostError("Discord asked for a new one.")
        elif frame.opcode == frames.Opcode.INVALID_SESSION:
            if bytes(frame.payload) != b"true":
                self._session.forget()
            raise sockets.LostError(
                "Discord refused the session.",
                # Only a few sessions may start every five seconds.
                pause=random.uniform(1, 5),
            )
        else:
            _log.debug(
                "%sIgnored a frame with the new opcode %d",
                self._session.label,
                frame.opcode,
            )

    def _measure(self) -> None:
        """Notes how long Discord took to answer a heartbeat."""
        if self._beat_at is None:
            return  # Nobody asked for this answer.
        self.latency = self._clock.time() - self._beat_at
        self._beat_at = None
        self._session.confirm(self._goodbyes)
        _log.debug(
            "%sDiscord answered a heartbeat after %.0f ms",
            self._session.label,
            self.latency * 1000,
        )

    def _dispatch(self, frame: frames.Frame) -> None:
        """Turns a frame into an event. An unreadable one is skipped."""
        self._session.advance(frame.sequence)
        name = frame.name or ""
        _log.debug("%sThe event %s came", self._session.label, name)
        try:
            event = events.decode(name, frame.payload, client=self._rest)
        except errors.DecodeError as error:
            if name in _ANSWERS:
                raise
            # The text names the field and never shows what was in it.
            _log.error(
                "%sSkipped the event %s. %s", self._session.label, name, error
            )
            return
        if isinstance(event, events.Ready | events.Resumed):
            self._accept(event)
        self._inbox.put(self._session.note(event))

    def _accept(self, event: events.Ready | events.Resumed) -> None:
        """Starts to send, because Discord listens now."""
        label = self._session.label
        if not self._session.was_accepted:
            level = self._session.choose_level(logging.INFO)
            _log.log(level, "%sConnected to Discord", label)
        elif isinstance(event, events.Resumed):
            _log.info("%sThe connection is back. Nothing was missed", label)
        else:
            _log.info("%sThe connection is back, in a new session", label)
        self._session.accept(event)
        self._accepted.set()
        self._accepted_at = self._clock.time()


def _reason_of(job: asyncio.Task[NoReturn]) -> sockets.LostError:
    """Returns why a job ended.

    Raises:
        Exception: The user's `before_identify` failed.
    """
    try:
        job.result()
    except sockets.LostError as lost:
        return lost
    except asyncio.CancelledError:
        return sockets.LostError("`before_identify` was cancelled.")
