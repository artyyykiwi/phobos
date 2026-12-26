"""Turns Discord's JSON into events."""

from collections.abc import Mapping
import re
from typing import Final

import msgspec

from phobos import errors
from phobos import models
from phobos.events import base
from phobos.events import channels
from phobos.events import guilds
from phobos.events import interactions
from phobos.events import messages
from phobos.events import presences
from phobos.events import sessions
from phobos.events import voice


def name_of(kind: type[base.Event]) -> str:
    """Returns Discord's name: `MessageCreate` is `MESSAGE_CREATE`."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", "_", kind.__name__).upper()


KINDS: Final[Mapping[str, type[base.Event]]] = {
    name_of(kind): kind
    for kind in (
        channels.ChannelCreate,
        channels.ChannelDelete,
        channels.ChannelUpdate,
        channels.ThreadCreate,
        channels.ThreadDelete,
        channels.ThreadListSync,
        channels.ThreadUpdate,
        guilds.GuildCreate,
        guilds.GuildDelete,
        guilds.GuildMemberAdd,
        guilds.GuildMemberRemove,
        guilds.GuildMemberUpdate,
        guilds.GuildRoleCreate,
        guilds.GuildRoleDelete,
        guilds.GuildRoleUpdate,
        guilds.GuildUpdate,
        interactions.InteractionCreate,
        messages.MessageCreate,
        messages.MessageDelete,
        messages.MessageDeleteBulk,
        messages.MessageUpdate,
        sessions.Ready,
        sessions.Resumed,
        voice.VoiceServerUpdate,
        voice.VoiceStateUpdate,
    )
}
"""Every event that Phobos knows, by Discord's name."""


def decode(name: str, raw: bytes | msgspec.Raw) -> base.Event:
    """Reads one event.

    Args:
        name: Discord's name, such as `MESSAGE_CREATE`.
        raw: The JSON of the event itself, without the frame around it.

    Returns:
        The event, or an `UnknownEvent` that keeps the JSON.

    Raises:
        errors.DecodeError: A known event does not fit its class.
    """
    kind = KINDS.get(name)
    if kind is None:
        return base.UnknownEvent(name=name, data=bytes(raw))
    if bytes(raw) == b"null":
        raw = b"{}"  # Some events carry no data at all.
    try:
        return models.decode(raw, kind)
    except errors.DecodeError:
        if kind is not guilds.GuildCreate:
            raise
    return models.decode(presences.drop_strange(bytes(raw)), kind)
