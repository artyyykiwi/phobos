"""What a call needs, and where it comes from. No network."""

import time
from typing import Final

from phobos import events
from phobos import models

# The two events of one move come right after each other.
_MOVE_SECONDS: Final = 1.0


class VoiceSession(models.Model, frozen=True, kw_only=True):
    """The key to one call. It works once, and only for this channel."""

    guild_id: models.Snowflake
    channel_id: models.Snowflake
    user_id: models.Snowflake
    """The bot itself."""

    session_id: str
    """From the event `VOICE_STATE_UPDATE`."""

    token: models.Secret
    """From the event `VOICE_SERVER_UPDATE`, and only for this call."""

    endpoint: str
    """From the same event, such as `rotterdam1.discord.media:443`."""

    @property
    def url(self) -> str:
        """Where to connect. Only tests give an address with `ws://`."""
        has_scheme = "://" in self.endpoint
        return self.endpoint if has_scheme else f"wss://{self.endpoint}"


class Handshake:
    """Turns two events of the main gateway into a `VoiceSession`.

    Discord sends them after the bot asks to join, in any order. Give
    this object every event as soon as it arrives. It ignores what is
    not about the bot's own calls in this server.

    A token belongs to one channel, so after a move this object waits
    for a new one. A token that came less than a second before the move
    counts as new, because the events have no fixed order.
    """

    def __init__(self, *, user_id: int, guild_id: int) -> None:
        """Starts without knowing anything.

        Args:
            user_id: The bot, for example `Ready.user.id`.
            guild_id: The server with the voice channel.
        """
        self._user_id = user_id
        self._guild_id = guild_id
        self._state: events.VoiceStateUpdate | None = None
        self._server: events.VoiceServerUpdate | None = None
        self._early_until = 0.0

    def feed(self, event: events.Event) -> VoiceSession | None:
        """Looks at an event.

        Returns:
            A session as soon as both events are there. Another one
            follows when the bot is moved to a different channel, or
            when Discord changes the voice server. Then the old call is
            over, and the new session starts the next one.
        """
        if (
            isinstance(event, events.VoiceStateUpdate)
            and event.user_id == self._user_id
            and event.guild_id == self._guild_id
        ):
            return self._read_state(event)
        if (
            isinstance(event, events.VoiceServerUpdate)
            and event.guild_id == self._guild_id
        ):
            return self._read_server(event)
        return None

    def _read_state(
        self, state: events.VoiceStateUpdate
    ) -> VoiceSession | None:
        """Learns where the bot is."""
        before, self._state = self._state, state
        if state.channel_id is None:  # The bot left.
            self._state = self._server = None
        elif before is not None:
            if (state.channel_id, state.session_id) == (
                before.channel_id,
                before.session_id,
            ):
                return None  # Somebody only muted the bot.
            if time.monotonic() >= self._early_until:
                self._server = None  # A new one is on its way.
        self._early_until = 0.0
        return self._build()

    def _read_server(
        self, server: events.VoiceServerUpdate
    ) -> VoiceSession | None:
        """Learns where to connect."""
        # The second one for a channel is its new voice server. Or the
        # bot moves, and the channel comes next. Only the time tells.
        is_second = self._state is not None and self._server is not None
        self._early_until = (
            time.monotonic() + _MOVE_SECONDS if is_second else 0.0
        )
        # Without an endpoint, Discord is looking for another server.
        self._server = server if server.endpoint else None
        return self._build()

    def _build(self) -> VoiceSession | None:
        """Joins both events, if they are there."""
        state, server = self._state, self._server
        if (
            state is None
            or state.channel_id is None
            or not state.session_id
            or server is None
            or not server.endpoint
        ):
            return None
        return VoiceSession(
            guild_id=server.guild_id,
            channel_id=state.channel_id,
            user_id=state.user_id,
            session_id=state.session_id,
            token=server.token,
            endpoint=server.endpoint,
        )
