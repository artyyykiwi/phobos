"""One class for each thing that happens. No network code."""

from phobos.events.base import Event
from phobos.events.base import UnknownEvent
from phobos.events.channels import ChannelCreate
from phobos.events.channels import ChannelDelete
from phobos.events.channels import ChannelEvent
from phobos.events.channels import ChannelUpdate
from phobos.events.channels import ThreadCreate
from phobos.events.channels import ThreadDelete
from phobos.events.channels import ThreadEvent
from phobos.events.channels import ThreadListSync
from phobos.events.channels import ThreadUpdate
from phobos.events.guilds import GuildCreate
from phobos.events.guilds import GuildDelete
from phobos.events.guilds import GuildMemberAdd
from phobos.events.guilds import GuildMemberRemove
from phobos.events.guilds import GuildMemberUpdate
from phobos.events.guilds import GuildRoleCreate
from phobos.events.guilds import GuildRoleDelete
from phobos.events.guilds import GuildRoleUpdate
from phobos.events.guilds import GuildUpdate
from phobos.events.guilds import MemberEvent
from phobos.events.guilds import RoleEvent
from phobos.events.interactions import InteractionCreate
from phobos.events.messages import MessageCreate
from phobos.events.messages import MessageDelete
from phobos.events.messages import MessageDeleteBulk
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
    "GuildMemberUpdate",
    "GuildRoleCreate",
    "GuildRoleDelete",
    "GuildRoleUpdate",
    "GuildUpdate",
    "InteractionCreate",
    "MemberEvent",
    "MessageCreate",
    "MessageDelete",
    "MessageDeleteBulk",
    "MessageEvent",
    "MessageUpdate",
    "Ready",
    "Resumed",
    "RoleEvent",
    "ThreadCreate",
    "ThreadDelete",
    "ThreadEvent",
    "ThreadListSync",
    "ThreadUpdate",
    "UnknownEvent",
    "VoiceServerUpdate",
    "VoiceStateUpdate",
    "decode",
    "name_of",
]
