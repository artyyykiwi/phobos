"""One class for each thing that happens. No network code."""

from phobos.events.auto_moderation import AutoModerationActionExecution
from phobos.events.auto_moderation import AutoModerationRuleCreate
from phobos.events.auto_moderation import AutoModerationRuleDelete
from phobos.events.auto_moderation import AutoModerationRuleEvent
from phobos.events.auto_moderation import AutoModerationRuleUpdate
from phobos.events.base import Event
from phobos.events.base import UnknownEvent
from phobos.events.channels import ChannelCreate
from phobos.events.channels import ChannelDelete
from phobos.events.channels import ChannelEvent
from phobos.events.channels import ChannelPinsUpdate
from phobos.events.channels import ChannelUpdate
from phobos.events.channels import ThreadCreate
from phobos.events.channels import ThreadDelete
from phobos.events.channels import ThreadEvent
from phobos.events.channels import ThreadListSync
from phobos.events.channels import ThreadMembersUpdate
from phobos.events.channels import ThreadMemberUpdate
from phobos.events.channels import ThreadUpdate
from phobos.events.expressions import GuildEmojisUpdate
from phobos.events.expressions import GuildSoundboardSoundCreate
from phobos.events.expressions import GuildSoundboardSoundDelete
from phobos.events.expressions import GuildSoundboardSoundsUpdate
from phobos.events.expressions import GuildSoundboardSoundUpdate
from phobos.events.expressions import GuildStickersUpdate
from phobos.events.expressions import SoundboardSounds
from phobos.events.guilds import GuildCreate
from phobos.events.guilds import GuildDelete
from phobos.events.guilds import GuildMemberAdd
from phobos.events.guilds import GuildMemberRemove
from phobos.events.guilds import GuildMembersChunk
from phobos.events.guilds import GuildMemberUpdate
from phobos.events.guilds import GuildRoleCreate
from phobos.events.guilds import GuildRoleDelete
from phobos.events.guilds import GuildRoleUpdate
from phobos.events.guilds import GuildUpdate
from phobos.events.guilds import MemberEvent
from phobos.events.guilds import RoleEvent
from phobos.events.integrations import GuildIntegrationsUpdate
from phobos.events.integrations import IntegrationCreate
from phobos.events.integrations import IntegrationDelete
from phobos.events.integrations import IntegrationEvent
from phobos.events.integrations import IntegrationUpdate
from phobos.events.integrations import WebhooksUpdate
from phobos.events.interactions import ApplicationCommandPermissionsUpdate
from phobos.events.interactions import InteractionCreate
from phobos.events.invites import InviteCreate
from phobos.events.invites import InviteDelete
from phobos.events.invites import InviteEvent
from phobos.events.limits import RateLimited
from phobos.events.messages import MessageCreate
from phobos.events.messages import MessageDelete
from phobos.events.messages import MessageDeleteBulk
from phobos.events.messages import MessageEvent
from phobos.events.messages import MessageUpdate
from phobos.events.moderation import GuildAuditLogEntryCreate
from phobos.events.moderation import GuildBanAdd
from phobos.events.moderation import GuildBanRemove
from phobos.events.monetization import EntitlementCreate
from phobos.events.monetization import EntitlementDelete
from phobos.events.monetization import EntitlementEvent
from phobos.events.monetization import EntitlementUpdate
from phobos.events.monetization import SubscriptionCreate
from phobos.events.monetization import SubscriptionDelete
from phobos.events.monetization import SubscriptionEvent
from phobos.events.monetization import SubscriptionUpdate
from phobos.events.polls import MessagePollVoteAdd
from phobos.events.polls import MessagePollVoteRemove
from phobos.events.polls import PollVoteEvent
from phobos.events.reactions import MessageReactionAdd
from phobos.events.reactions import MessageReactionRemove
from phobos.events.reactions import MessageReactionRemoveAll
from phobos.events.reactions import MessageReactionRemoveEmoji
from phobos.events.reactions import ReactionEvent
from phobos.events.reading import KINDS
from phobos.events.reading import decode
from phobos.events.reading import name_of
from phobos.events.schedules import GuildScheduledEventCreate
from phobos.events.schedules import GuildScheduledEventDelete
from phobos.events.schedules import GuildScheduledEventUpdate
from phobos.events.schedules import GuildScheduledEventUserAdd
from phobos.events.schedules import GuildScheduledEventUserRemove
from phobos.events.schedules import ScheduledEventEvent
from phobos.events.sessions import Ready
from phobos.events.sessions import Resumed
from phobos.events.stages import StageInstanceCreate
from phobos.events.stages import StageInstanceDelete
from phobos.events.stages import StageInstanceEvent
from phobos.events.stages import StageInstanceUpdate
from phobos.events.users import PresenceUpdate
from phobos.events.users import TypingStart
from phobos.events.users import UserUpdate
from phobos.events.voice import ChannelInfo
from phobos.events.voice import VoiceChannelEffectSend
from phobos.events.voice import VoiceChannelStartTimeUpdate
from phobos.events.voice import VoiceChannelStatusUpdate
from phobos.events.voice import VoiceServerUpdate
from phobos.events.voice import VoiceStateUpdate

__all__ = [
    "KINDS",
    "ApplicationCommandPermissionsUpdate",
    "AutoModerationActionExecution",
    "AutoModerationRuleCreate",
    "AutoModerationRuleDelete",
    "AutoModerationRuleEvent",
    "AutoModerationRuleUpdate",
    "ChannelCreate",
    "ChannelDelete",
    "ChannelEvent",
    "ChannelInfo",
    "ChannelPinsUpdate",
    "ChannelUpdate",
    "EntitlementCreate",
    "EntitlementDelete",
    "EntitlementEvent",
    "EntitlementUpdate",
    "Event",
    "GuildAuditLogEntryCreate",
    "GuildBanAdd",
    "GuildBanRemove",
    "GuildCreate",
    "GuildDelete",
    "GuildEmojisUpdate",
    "GuildIntegrationsUpdate",
    "GuildMemberAdd",
    "GuildMemberRemove",
    "GuildMemberUpdate",
    "GuildMembersChunk",
    "GuildRoleCreate",
    "GuildRoleDelete",
    "GuildRoleUpdate",
    "GuildScheduledEventCreate",
    "GuildScheduledEventDelete",
    "GuildScheduledEventUpdate",
    "GuildScheduledEventUserAdd",
    "GuildScheduledEventUserRemove",
    "GuildSoundboardSoundCreate",
    "GuildSoundboardSoundDelete",
    "GuildSoundboardSoundUpdate",
    "GuildSoundboardSoundsUpdate",
    "GuildStickersUpdate",
    "GuildUpdate",
    "IntegrationCreate",
    "IntegrationDelete",
    "IntegrationEvent",
    "IntegrationUpdate",
    "InteractionCreate",
    "InviteCreate",
    "InviteDelete",
    "InviteEvent",
    "MemberEvent",
    "MessageCreate",
    "MessageDelete",
    "MessageDeleteBulk",
    "MessageEvent",
    "MessagePollVoteAdd",
    "MessagePollVoteRemove",
    "MessageReactionAdd",
    "MessageReactionRemove",
    "MessageReactionRemoveAll",
    "MessageReactionRemoveEmoji",
    "MessageUpdate",
    "PollVoteEvent",
    "PresenceUpdate",
    "RateLimited",
    "ReactionEvent",
    "Ready",
    "Resumed",
    "RoleEvent",
    "ScheduledEventEvent",
    "SoundboardSounds",
    "StageInstanceCreate",
    "StageInstanceDelete",
    "StageInstanceEvent",
    "StageInstanceUpdate",
    "SubscriptionCreate",
    "SubscriptionDelete",
    "SubscriptionEvent",
    "SubscriptionUpdate",
    "ThreadCreate",
    "ThreadDelete",
    "ThreadEvent",
    "ThreadListSync",
    "ThreadMemberUpdate",
    "ThreadMembersUpdate",
    "ThreadUpdate",
    "TypingStart",
    "UnknownEvent",
    "UserUpdate",
    "VoiceChannelEffectSend",
    "VoiceChannelStartTimeUpdate",
    "VoiceChannelStatusUpdate",
    "VoiceServerUpdate",
    "VoiceStateUpdate",
    "WebhooksUpdate",
    "decode",
    "name_of",
]
