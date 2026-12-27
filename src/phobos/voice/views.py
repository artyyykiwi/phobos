"""What the user's side sees of a call."""

import asyncio
import collections
from collections.abc import Awaitable, Callable
import logging
from typing import Final, Self
import weakref

from phobos import models
from phobos.voice.sound import packets

_log = logging.getLogger(__name__)

_MOST_PACKETS: Final = 5_000


class Listener:
    """The sound for one loop over a call."""

    def __init__(self, wait: Callable[[], Awaitable[None]]) -> None:
        """Starts without a sound.

        Args:
            wait: Waits until something happens in the call. It raises
                when the call is over.
        """
        self._wait = wait
        self._packets = collections.deque[packets.Packet]()
        self._lost = 0

    def add(self, packet: packets.Packet) -> None:
        """Adds a sound. If too many wait, all of them go."""
        if len(self._packets) == _MOST_PACKETS:
            self._lost += len(self._packets)
            self._packets.clear()
        self._packets.append(packet)

    def __aiter__(self) -> Self:
        """Returns itself, because it belongs to one loop."""
        return self

    async def __anext__(self) -> packets.Packet:
        """Waits for the next 20 ms of sound from anyone."""
        if self._lost:  # A loop that was cancelled never comes here.
            _log.warning(
                "The loop over the call is too slow. %d sounds are lost",
                self._lost,
            )
            self._lost = 0
        # While sounds are in line, nothing below waits. Then a loop
        # body that never waits either would stop the whole program.
        await asyncio.sleep(0)
        while not self._packets:
            await self._wait()
        return self._packets.popleft()


class CallView:
    """Collects what the call's thread reports.

    Only the user's loop may touch it. The thread uses `Loop.call`.
    """

    def __init__(self) -> None:
        """Starts before anything is known."""
        self.members = frozenset[models.Snowflake]()
        """The others in the call."""

        self.error: Exception | None = None
        """Why the call is over. `None` while it goes on."""

        self.privacy_code: str | None = None
        """The digits that everybody with the same keys has."""

        self._is_encrypted = False
        # A `break` tells nobody that a loop is over. But then nothing
        # else holds its listener, so it disappears from here.
        self._listeners = weakref.WeakSet[Listener]()
        self._changed = asyncio.Event()

    def show_members(self, members: frozenset[models.Snowflake]) -> None:
        """Learns who is in the call."""
        self.members = members

    def show_encryption(self, is_on: bool, privacy_code: str | None) -> None:
        """Learns whether the others can decrypt the bot's sound."""
        self._is_encrypted = is_on
        self.privacy_code = privacy_code
        self._changed.set()

    def show_packet(self, packet: packets.Packet) -> None:
        """Gives a sound to every loop. Without a loop, it is lost."""
        for listener in self._listeners:
            listener.add(packet)
        self._changed.set()

    def end(self, error: Exception) -> None:
        """Raises this error in all that waits. The first one counts."""
        self.error = self.error or error
        self.privacy_code = None
        self._is_encrypted = False
        self._changed.set()

    def listen(self) -> Listener:
        """Starts to collect sound for one loop."""
        listener = Listener(self._wait)
        self._listeners.add(listener)
        return listener

    async def wait_until_encrypted(self) -> None:
        """Waits until the bot has keys to send with."""
        while not self._is_encrypted:
            await self._wait()

    async def _wait(self) -> None:
        """Waits for any change, or raises if there cannot be one."""
        if self.error is not None:
            raise self.error
        self._changed.clear()
        await self._changed.wait()
