"""One class for each thing that happens. No network code."""

from phobos.events.base import Event
from phobos.events.base import UnknownEvent
from phobos.events.channels import ChannelCreate
from phobos.events.channels import ChannelDelete
from phobos.events.channels import ChannelEvent
from phobos.events.channels import ChannelUpdate
from phobos.events.guilds import GuildCreate
from phobos.events.guilds import GuildDelete
from phobos.events.guilds import GuildMemberAdd
from phobos.events.guilds import GuildMemberRemove
from phobos.events.guilds import GuildUpdate
from phobos.events.guilds import MemberEvent
from phobos.events.interactions import InteractionCreate
from phobos.events.messages import MessageCreate
from phobos.events.messages import MessageDelete
from phobos.events.messages import MessageEvent
from phobos.events.messages import MessageUpdate
from phobos.events.reading import KINDS
from phobos.events.reading import decode
from phobos.events.reading import name_of
from phobos.events.sessions import Ready
from phobos.events.sessions import Resumed
from phobos.events.voice import VoiceServerUpdate
from phobos.events.voice import VoiceStateUpdate

__all__ = [
    "KINDS",
    "ChannelCreate",
    "ChannelDelete",
    "ChannelEvent",
    "ChannelUpdate",
    "Event",
    "GuildCreate",
    "GuildDelete",
    "GuildMemberAdd",
    "GuildMemberRemove",
    "GuildUpdate",
    "InteractionCreate",
    "MemberEvent",
    "MessageCreate",
    "MessageDelete",
    "MessageEvent",
    "MessageUpdate",
    "Ready",
    "Resumed",
    "UnknownEvent",
    "VoiceServerUpdate",
    "VoiceStateUpdate",
    "decode",
    "name_of",
]
