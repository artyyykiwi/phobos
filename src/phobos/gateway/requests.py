"""Checks what people ask for, because Discord would not explain it."""

from collections.abc import Iterable
from typing import Final

from phobos import intents as intents_lib
from phobos import models
from phobos.gateway import frames

_MOST_MEMBERS: Final = 100
"""Discord finds no more, unless you ask for everyone."""

_MOST_NONCE_BYTES: Final = 32


def ask_for_members(
    guild_id: int,
    *,
    query: str | None,
    limit: int | None,
    user_ids: Iterable[int] | None,
    presences: bool,
    nonce: str | None,
    intents: intents_lib.Intents,
) -> frames.RequestGuildMembers:
    """Makes the request that `GatewayClient` explains.

    Raises:
        ValueError: Discord would not answer it, or not in full.
    """
    if query is not None and user_ids is not None:
        raise ValueError("Use either `query` or `user_ids`, not both.")
    if limit is not None and not query:
        raise ValueError(
            "`limit` works only with `query`. Leave it out to ask for "
            "everyone or for `user_ids`."
        )
    if nonce is not None and len(nonce.encode()) > _MOST_NONCE_BYTES:
        raise ValueError(
            f"nonce has {len(nonce.encode())} bytes, but Discord ignores "
            f"one with more than {_MOST_NONCE_BYTES}."
        )
    if presences:
        _need(intents, intents_lib.Intents.GUILD_PRESENCES, "presences=True")
    guild = models.Snowflake(guild_id)
    if user_ids is not None:
        chosen = tuple(models.Snowflake(user_id) for user_id in user_ids)
        if not 1 <= len(chosen) <= _MOST_MEMBERS:
            raise ValueError(
                f"user_ids must have 1 to {_MOST_MEMBERS} IDs, but there are "
                f"{len(chosen)}. Leave it out to ask for everyone."
            )
        return frames.RequestGuildMembers(
            guild_id=guild, user_ids=chosen, presences=presences, nonce=nonce
        )
    if not query:
        _need(intents, intents_lib.Intents.GUILD_MEMBERS, "Everyone")
        limit = 0  # Discord's word for all of them.
    elif limit is None:
        limit = _MOST_MEMBERS
    elif not 1 <= limit <= _MOST_MEMBERS:
        raise ValueError(
            f"limit must be from 1 to {_MOST_MEMBERS}, but it is {limit}."
        )
    return frames.RequestGuildMembers(
        guild_id=guild,
        query=query or "",
        limit=limit,
        presences=presences,
        nonce=nonce,
    )


def _need(
    intents: intents_lib.Intents, needed: intents_lib.Intents, what: str
) -> None:
    """Raises a `ValueError` if the bot did not ask for an intent."""
    if needed not in intents:
        raise ValueError(
            f"{what} needs the intent {needed.name}. Add it to `intents`, "
            "and turn it on in Discord's developer portal."
        )
