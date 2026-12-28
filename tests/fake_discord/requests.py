"""Which requests over the gateways the fake accepts.

It follows the tables under "Send Events" in Discord's documentation,
and for calls the examples under "Voice Connections". They do not say
what happens to a wrong request, so the fakes close with 4002 and 4020,
which nobody misses.

In two places it is stricter than Discord on purpose. The table has the
status `offline`, but a bot that is connected should say `invisible`.
And without the intent for presences, Discord only leaves them out of
its answer. A bot that asks for them anyway has a mistake in it.
"""

from collections.abc import Mapping
from typing import Annotated, Any, Final, Literal

import msgspec

type _ID = Annotated[str, msgspec.Meta(pattern=r"^[0-9]{1,20}$")]

_GUILD_MEMBERS: Final = 1 << 1
_GUILD_PRESENCES: Final = 1 << 8
_MOST_NONCE: Final = 32


class _Strict(msgspec.Struct, forbid_unknown_fields=True, kw_only=True):
    """A misspelled field is a mistake."""


class _Activity(_Strict):
    # A bot can set only these four.
    name: Annotated[str, msgspec.Meta(min_length=1)]
    type: Annotated[int, msgspec.Meta(ge=0, le=5)]
    state: str | msgspec.UnsetType = msgspec.UNSET
    url: str | msgspec.UnsetType = msgspec.UNSET


class Presence(_Strict):
    """What a bot shows. All four fields must be there."""

    since: int | None
    activities: list[_Activity]
    status: Literal["online", "dnd", "idle", "invisible"]
    afk: bool


class _Properties(_Strict):
    os: str
    browser: str
    device: str


class _Greeting(_Strict):
    token: str
    properties: _Properties
    intents: Annotated[int, msgspec.Meta(ge=0)]
    compress: bool = False
    large_threshold: Annotated[int, msgspec.Meta(ge=50, le=250)] = 50
    shard: tuple[int, int] = (0, 1)
    presence: Presence | msgspec.UnsetType = msgspec.UNSET
    capabilities: int = 0


class _Return(_Strict):
    token: str
    session_id: str
    seq: int


class _VoiceState(_Strict):
    guild_id: _ID
    channel_id: _ID | None
    self_mute: bool
    self_deaf: bool


class _Members(_Strict):
    guild_id: _ID
    query: str | msgspec.UnsetType = msgspec.UNSET
    limit: Annotated[int, msgspec.Meta(ge=0)] | msgspec.UnsetType = (
        msgspec.UNSET
    )
    user_ids: (
        Annotated[list[_ID], msgspec.Meta(min_length=1, max_length=100)]
        | msgspec.UnsetType
    ) = msgspec.UNSET
    presences: bool = False
    nonce: str = ""


class _Sounds(_Strict):
    guild_ids: Annotated[list[_ID], msgspec.Meta(min_length=1)]


class _ChannelInfo(_Strict):
    guild_id: _ID
    fields: Annotated[
        list[Literal["status", "voice_start_time"]],
        msgspec.Meta(min_length=1),
    ]


class _Caller(_Strict):
    server_id: _ID
    user_id: _ID
    session_id: str
    token: str
    max_dave_protocol_version: int = 0


class _Address(_Strict):
    address: str
    port: Annotated[int, msgspec.Meta(ge=1, lt=2**16)]
    mode: str


class _Protocol(_Strict):
    protocol: str
    data: _Address


class _Beat(_Strict):
    t: int
    seq_ack: int


class _Speaking(_Strict):
    speaking: Annotated[int, msgspec.Meta(ge=0, le=7)]
    delay: int
    ssrc: int


class _Transition(_Strict):
    transition_id: int


_KINDS: Final[Mapping[int, type[_Strict]]] = {
    2: _Greeting,
    3: Presence,
    4: _VoiceState,
    6: _Return,
    8: _Members,
    31: _Sounds,
    43: _ChannelInfo,
}

_CALL_KINDS: Final[Mapping[int, type[_Strict]]] = {
    0: _Caller,
    1: _Protocol,
    3: _Beat,
    5: _Speaking,
    23: _Transition,
    31: _Transition,
}
"""The same for the voice gateway. The others there are binary."""


def find_mistake(opcode: int, payload: object, intents: int) -> str | None:
    """Returns what is wrong with a request, or None.

    Args:
        opcode: Which request it is. A heartbeat is not known here, and
            nothing is wrong with it.
        payload: What came with it.
        intents: What the bot asked for in its greeting.
    """
    kind = _KINDS.get(opcode)
    if kind is None:
        return None
    try:
        request: Any = msgspec.convert(payload, kind)
    except msgspec.ValidationError as error:
        return str(error)
    if isinstance(request, _Members):
        return _find_mistake_in_members(request, intents)
    return None


def find_mistake_in_call(opcode: int, payload: object) -> str | None:
    """Does the same for a frame of the voice gateway."""
    kind = _CALL_KINDS.get(opcode)
    if kind is None:
        return None if isinstance(payload, bytes) else "It must be binary"
    try:
        msgspec.convert(payload, kind)
    except msgspec.ValidationError as error:
        return str(error)
    return None


def _find_mistake_in_members(request: _Members, intents: int) -> str | None:
    """Checks what no type can say."""
    by_name = request.query is not msgspec.UNSET
    by_id = request.user_ids is not msgspec.UNSET
    is_everyone = request.query == ""
    mistakes = {
        "It needs either query or user_ids": by_name == by_id,
        "query needs a limit": by_name and request.limit is msgspec.UNSET,
        "query finds 1 to 100": by_name
        and not is_everyone
        and request.limit not in range(1, 101),
        "Everyone needs the intent GUILD_MEMBERS": is_everyone
        and not intents & _GUILD_MEMBERS,
        "presences needs the intent GUILD_PRESENCES": request.presences
        and not intents & _GUILD_PRESENCES,
        "The nonce is too long": len(request.nonce.encode()) > _MOST_NONCE,
    }
    return next((text for text, is_so in mistakes.items() if is_so), None)
