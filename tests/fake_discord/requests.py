"""Which requests over the gateway the fake accepts.

It follows the tables under "Send Events" in Discord's documentation.
They do not say what happens to a wrong request, so the fake closes with
4002, which nobody misses.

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


_KINDS: Final[Mapping[int, type[_Strict]]] = {
    3: Presence,
    8: _Members,
    31: _Sounds,
    43: _ChannelInfo,
}


def find_mistake(opcode: int, payload: object, intents: int) -> str | None:
    """Returns what is wrong with a request, or None.

    Args:
        opcode: Which request it is. Others than the four are not known
            here, and nothing is wrong with them.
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
