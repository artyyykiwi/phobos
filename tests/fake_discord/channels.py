"""The voice channels of one server, seen from Discord's gateway."""

import types
from typing import Any, Final, Protocol, Self

from fake_discord import voice

VOICE_STATES: Final = 1 << 7
"""The intent without which Discord sends no VOICE_STATE_UPDATE."""


class Session(Protocol):
    """What knows the intents of a client, and sends events to it."""

    identify: dict[str, Any]

    async def send(self, name: str, data: object = None) -> None: ...


class FakeChannels:
    """Lets a bot in and out, as Discord does.

    Example:
        async with FakeGateway() as discord, FakeChannels(1, 2, 3) as there:
            discord.voice = there  # Server 1 with the channels 2 and 3.
    """

    def __init__(self, guild_id: int, *channel_ids: int) -> None:
        """Every attribute can change at any time."""
        self.guild_id = guild_id
        self.rooms = {
            number: voice.FakeVoice(number) for number in channel_ids
        }
        """The voice server of each channel."""

        self.closed = set[int]()
        """Channels that are full, or that the bot may not enter."""

        self.bot_id = 1
        self.place: int | None = None
        """Where the bot is."""

        self.wishes: list[int | None] = []
        """Every channel that the bot asked for. `None` is a goodbye."""

        self.states: list[dict[str, Any]] = []
        """What the bot said about itself with each wish."""

        self._session: Session | None = None
        self._visits = 0

    async def __aenter__(self) -> Self:
        """Opens all voice servers."""
        for room in self.rooms.values():
            await room.__aenter__()
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Closes them, and raises if a client broke a rule."""
        for room in self.rooms.values():
            await room.__aexit__(kind, error, trace)

    async def answer(self, session: Session, state: dict[str, Any]) -> None:
        """Does what a bot asks for with an UPDATE_VOICE_STATE."""
        self._session = session
        wish = (
            None if state["channel_id"] is None else int(state["channel_id"])
        )
        self.wishes.append(wish)
        self.states.append(state)
        # Discord does not say why it refuses. It says nothing at all.
        if wish not in self.closed:
            await self.move(wish)

    async def move(self, channel_id: int | None) -> None:
        """Puts the bot into another channel, or out of all of them."""
        before, self.place = self.place, channel_id
        if before == channel_id:
            return
        if before is not None:
            self.rooms[before].visits[self.bot_id] = None
            await self._end_call(before, 4014)
        else:
            self._visits += 1  # Each visit has a session of its own.
        if channel_id is not None:
            self.rooms[channel_id].visits[self.bot_id] = self._session_id
        await self._send_state()
        if channel_id is not None:
            await self.send_server()

    async def change_server(self) -> None:
        """Lets the call go on at another computer."""
        assert self.place is not None
        self.rooms[self.place].token += "-new"
        await self._end_call(self.place, 4022)
        await self.send_server()

    async def send_server(self) -> None:
        """Says where the voice server of the bot is."""
        assert self._session is not None
        assert self.place is not None
        room = self.rooms[self.place]
        await self._session.send(
            "VOICE_SERVER_UPDATE",
            {
                "guild_id": str(self.guild_id),
                "token": room.token,
                "endpoint": room.url,
            },
        )

    @property
    def _session_id(self) -> str:
        """The session of the visit of now."""
        return f"visit-{self._visits}"

    async def _send_state(self) -> None:
        """Says where the bot is, if it has asked for such events."""
        assert self._session is not None
        if self._session.identify.get("intents", 0) & VOICE_STATES:
            await self._session.send(
                "VOICE_STATE_UPDATE",
                {
                    "guild_id": str(self.guild_id),
                    "channel_id": self.place and str(self.place),
                    "user_id": str(self.bot_id),
                    "session_id": self._session_id,
                },
            )

    async def _end_call(self, channel_id: int, code: int) -> None:
        """Hangs up, if the bot has not done it yet."""
        for caller in list(self.rooms[channel_id].callers):
            is_bot = caller.identify and caller.user_id == self.bot_id
            if is_bot and caller.is_open:
                await caller.close(code)
