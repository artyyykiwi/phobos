"""What survives a lost connection. No network and no clock."""

from collections.abc import Mapping
from typing import Final

import msgspec

from phobos import errors
from phobos import events
from phobos.gateway import frames

# Connecting again gives the same answer, so a person has to help.
_FINAL: Final[Mapping[int, str]] = {
    4004: "The token is wrong. Copy it again from the developer portal.",
    4010: "This shard does not exist. Check the numbers in `shard`.",
    4011: "The bot is in too many servers for one connection. Use shards.",
    4012: "Discord no longer speaks this version. Update Phobos.",
    4013: "The intents contain a number that Discord does not know.",
    4014: (
        "The bot may not use a privileged intent. Turn it on in the "
        "developer portal, or do not ask for it."
    ),
}
_SESSION_IS_OVER: Final = frozenset({4007, 4009})


class Session:
    """Knows how to greet Discord, and what a close code means."""

    def __init__(self, identify: frames.Identify, *, url: str) -> None:
        """Starts without a session, so the first greeting makes one."""
        self._identify = identify
        self._first_url = url
        self._ready: events.Ready | None = None
        self._sequence: int | None = None
        self._is_accepted = False
        self._try_first_url = False

    @property
    def sequence(self) -> int | None:
        """The number of the newest event."""
        return self._sequence

    @property
    def url(self) -> str:
        """Where to connect next.

        Each session has its own address. If Discord does not accept the
        client there, every second try goes to the first address, which
        can resume too.
        """
        if self._ready is None or self._try_first_url:
            return self._first_url
        return self._ready.resume_gateway_url or self._first_url

    @property
    def greeting(self) -> frames.Identify | frames.Resume:
        """What to say after HELLO."""
        if self._ready is None:
            return self._identify
        return frames.Resume(
            token=self._identify.token,
            session_id=self._ready.session_id,
            sequence=self._sequence,
        )

    @property
    def presence(self) -> frames.UpdatePresence | None:
        """What people should see of the bot, if somebody chose it."""
        return self._identify.presence

    def show(self, presence: frames.UpdatePresence) -> None:
        """Puts a presence into the greeting of every new session.

        Discord forgets it together with the old session.
        """
        self._identify = msgspec.structs.replace(
            self._identify, presence=presence
        )

    def advance(self, sequence: int | None) -> None:
        """Remembers the number of an event, if it has one."""
        if sequence is not None:
            self._sequence = sequence

    def accept(self, event: events.Ready | events.Resumed) -> None:
        """Notes that Discord accepted the greeting."""
        self._is_accepted = True
        if isinstance(event, events.Ready):
            self._ready = event

    def forget(self) -> None:
        """Makes the next greeting start a new session."""
        self._ready = None
        self._sequence = None

    def lose(self, code: int | None) -> None:
        """Learns that the connection ended.

        Args:
            code: Discord's close code, or `None` if there was none.

        Raises:
            errors.GatewayClosedError: Connecting again cannot help.
        """
        if code is not None and code in _FINAL:
            raise errors.GatewayClosedError(code, _FINAL[code])
        if code in _SESSION_IS_OVER or self._ready is None:
            self.forget()
        self._try_first_url = not (self._is_accepted or self._try_first_url)
        self._is_accepted = False
