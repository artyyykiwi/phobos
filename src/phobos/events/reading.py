"""Turns Discord's JSON into events."""

from collections.abc import Mapping
import re
from typing import Final

import msgspec

from phobos import errors
from phobos import models
from phobos.events import base
from phobos.events.applications import authorizations
from phobos.events.applications import interactions
from phobos.events.applications import monetization
from phobos.events.channels import channels
from phobos.events.channels import stages
from phobos.events.channels import voice
from phobos.events.connection import limits
from phobos.events.connection import sessions
from phobos.events.games import messages as game_messages
from phobos.events.guilds import expressions
from phobos.events.guilds import guilds
from phobos.events.guilds import integrations
from phobos.events.guilds import invites
from phobos.events.guilds import schedules
from phobos.events.messages import messages
from phobos.events.messages import polls
from phobos.events.messages import reactions
from phobos.events.moderation import auto_moderation
from phobos.events.moderation import moderation
from phobos.events.users import presences
from phobos.events.users import users


def name_of(kind: type[base.Event]) -> str:
    """Returns Discord's name: `MessageCreate` is `MESSAGE_CREATE`."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", "_", kind.__name__).upper()


KINDS: Final[Mapping[str, type[base.Event]]] = {
    name_of(kind): kind
    for kind in (
        auto_moderation.AutoModerationActionExecution,
        auto_moderation.AutoModerationRuleCreate,
        auto_moderation.AutoModerationRuleDelete,
        auto_moderation.AutoModerationRuleUpdate,
        channels.ChannelCreate,
        channels.ChannelDelete,
        channels.ChannelPinsUpdate,
        channels.ChannelUpdate,
        channels.ThreadCreate,
        channels.ThreadDelete,
        channels.ThreadListSync,
        channels.ThreadMemberUpdate,
        channels.ThreadMembersUpdate,
        channels.ThreadUpdate,
        expressions.GuildEmojisUpdate,
        expressions.GuildSoundboardSoundCreate,
        expressions.GuildSoundboardSoundDelete,
        expressions.GuildSoundboardSoundUpdate,
        expressions.GuildSoundboardSoundsUpdate,
        expressions.GuildStickersUpdate,
        expressions.SoundboardSounds,
        guilds.GuildCreate,
        guilds.GuildDelete,
        guilds.GuildMemberAdd,
        guilds.GuildMemberRemove,
        guilds.GuildMemberUpdate,
        guilds.GuildMembersChunk,
        guilds.GuildRoleCreate,
        guilds.GuildRoleDelete,
        guilds.GuildRoleUpdate,
        guilds.GuildUpdate,
        integrations.GuildIntegrationsUpdate,
        integrations.IntegrationCreate,
        integrations.IntegrationDelete,
        integrations.IntegrationUpdate,
        integrations.WebhooksUpdate,
        interactions.ApplicationCommandPermissionsUpdate,
        interactions.InteractionCreate,
        invites.InviteCreate,
        invites.InviteDelete,
        limits.RateLimited,
        messages.MessageCreate,
        messages.MessageDelete,
        messages.MessageDeleteBulk,
        messages.MessageUpdate,
        moderation.GuildAuditLogEntryCreate,
        moderation.GuildBanAdd,
        moderation.GuildBanRemove,
        monetization.EntitlementCreate,
        monetization.EntitlementDelete,
        monetization.EntitlementUpdate,
        monetization.SubscriptionCreate,
        monetization.SubscriptionDelete,
        monetization.SubscriptionUpdate,
        polls.MessagePollVoteAdd,
        polls.MessagePollVoteRemove,
        reactions.MessageReactionAdd,
        reactions.MessageReactionRemove,
        reactions.MessageReactionRemoveAll,
        reactions.MessageReactionRemoveEmoji,
        schedules.GuildScheduledEventCreate,
        schedules.GuildScheduledEventDelete,
        schedules.GuildScheduledEventUpdate,
        schedules.GuildScheduledEventUserAdd,
        schedules.GuildScheduledEventUserRemove,
        sessions.Ready,
        sessions.Resumed,
        stages.StageInstanceCreate,
        stages.StageInstanceDelete,
        stages.StageInstanceUpdate,
        users.PresenceUpdate,
        users.TypingStart,
        users.UserUpdate,
        voice.ChannelInfo,
        voice.VoiceChannelEffectSend,
        voice.VoiceChannelStartTimeUpdate,
        voice.VoiceChannelStatusUpdate,
        voice.VoiceServerUpdate,
        voice.VoiceStateUpdate,
    )
}
"""Every event of the gateway, by Discord's name."""

WEBHOOK_KINDS: Final[Mapping[str, type[base.Event]]] = {
    name_of(kind): kind
    for kind in (
        authorizations.ApplicationAuthorized,
        authorizations.ApplicationDeauthorized,
        game_messages.GameDirectMessageCreate,
        game_messages.GameDirectMessageDelete,
        game_messages.GameDirectMessageUpdate,
        game_messages.LobbyMessageCreate,
        game_messages.LobbyMessageDelete,
        game_messages.LobbyMessageUpdate,
        monetization.EntitlementCreate,
        monetization.EntitlementDelete,
        monetization.EntitlementUpdate,
    )
}
"""Every event that Discord can send to a web server, by its name."""

_WITH_PRESENCES: Final[frozenset[type[base.Event]]] = frozenset(
    {
        channels.ThreadMembersUpdate,
        guilds.GuildCreate,
        guilds.GuildMembersChunk,
        users.PresenceUpdate,
    }
)


def decode(
    name: str,
    raw: bytes | msgspec.Raw,
    *,
    client: models.ModelCalls | None = None,
) -> base.Event:
    """Reads one event.

    Args:
        name: Discord's name, such as `MESSAGE_CREATE`.
        raw: The JSON of the event itself, without the frame around it.
        client: What the objects in the event use to act, such as a
            `restful.RESTClient`. Without it, they cannot.

    Returns:
        The event, or an `UnknownEvent` that keeps the JSON.

    Raises:
        errors.DecodeError: A known event does not fit its class.
    """
    kind = KINDS.get(name) or WEBHOOK_KINDS.get(name)
    if kind is None:
        return base.UnknownEvent(name=name, data=bytes(raw))
    if bytes(raw) == b"null":
        raw = b"{}"  # Some events carry no data at all.
    try:
        return models.decode(raw, kind, client=client)
    except errors.DecodeError:
        if kind not in _WITH_PRESENCES:
            raise
    known = presences.drop_strange(bytes(raw))
    return models.decode(known, kind, client=client)
