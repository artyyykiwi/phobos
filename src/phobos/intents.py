"""Which events Discord should send to the bot."""

from collections.abc import Mapping
import enum
from typing import Final


class Intents(enum.IntFlag):
    """Groups of events. Join them with `|`.

    Ask only for what you need. Discord must approve the ones in
    `PRIVILEGED` for larger bots.
    """

    GUILDS = 1 << 0
    GUILD_MEMBERS = 1 << 1
    GUILD_MODERATION = 1 << 2
    GUILD_EXPRESSIONS = 1 << 3
    GUILD_INTEGRATIONS = 1 << 4
    GUILD_WEBHOOKS = 1 << 5
    GUILD_INVITES = 1 << 6
    GUILD_VOICE_STATES = 1 << 7
    GUILD_PRESENCES = 1 << 8
    GUILD_MESSAGES = 1 << 9
    GUILD_MESSAGE_REACTIONS = 1 << 10
    GUILD_MESSAGE_TYPING = 1 << 11
    DIRECT_MESSAGES = 1 << 12
    DIRECT_MESSAGE_REACTIONS = 1 << 13
    DIRECT_MESSAGE_TYPING = 1 << 14
    MESSAGE_CONTENT = 1 << 15
    GUILD_SCHEDULED_EVENTS = 1 << 16
    AUTO_MODERATION_CONFIGURATION = 1 << 20
    AUTO_MODERATION_EXECUTION = 1 << 21
    GUILD_MESSAGE_POLLS = 1 << 24
    DIRECT_MESSAGE_POLLS = 1 << 25


PRIVILEGED: Final = (
    Intents.GUILD_MEMBERS | Intents.GUILD_PRESENCES | Intents.MESSAGE_CONTENT
)
"""Intents that must be turned on in Discord's developer portal."""

UNPRIVILEGED: Final = Intents(
    sum(intent for intent in Intents if not intent & PRIVILEGED)
)
"""All others. They need nobody's permission."""

_BRINGS: Final[Mapping[Intents, str]] = {
    Intents.GUILDS: """
        GUILD_CREATE GUILD_UPDATE GUILD_DELETE
        GUILD_ROLE_CREATE GUILD_ROLE_UPDATE GUILD_ROLE_DELETE
        CHANNEL_CREATE CHANNEL_UPDATE CHANNEL_DELETE CHANNEL_PINS_UPDATE
        THREAD_CREATE THREAD_UPDATE THREAD_DELETE THREAD_LIST_SYNC
        THREAD_MEMBER_UPDATE THREAD_MEMBERS_UPDATE
        STAGE_INSTANCE_CREATE STAGE_INSTANCE_UPDATE STAGE_INSTANCE_DELETE
        VOICE_CHANNEL_STATUS_UPDATE VOICE_CHANNEL_START_TIME_UPDATE
    """,
    # GUILD_MEMBER_UPDATE is not here. Without the intent, it still
    # comes when the bot itself changes.
    Intents.GUILD_MEMBERS: """
        GUILD_MEMBER_ADD GUILD_MEMBER_REMOVE THREAD_MEMBERS_UPDATE
    """,
    Intents.GUILD_MODERATION: """
        GUILD_AUDIT_LOG_ENTRY_CREATE GUILD_BAN_ADD GUILD_BAN_REMOVE
    """,
    Intents.GUILD_EXPRESSIONS: """
        GUILD_EMOJIS_UPDATE GUILD_STICKERS_UPDATE
        GUILD_SOUNDBOARD_SOUND_CREATE GUILD_SOUNDBOARD_SOUND_UPDATE
        GUILD_SOUNDBOARD_SOUND_DELETE GUILD_SOUNDBOARD_SOUNDS_UPDATE
    """,
    Intents.GUILD_INTEGRATIONS: """
        GUILD_INTEGRATIONS_UPDATE
        INTEGRATION_CREATE INTEGRATION_UPDATE INTEGRATION_DELETE
    """,
    Intents.GUILD_WEBHOOKS: "WEBHOOKS_UPDATE",
    Intents.GUILD_INVITES: "INVITE_CREATE INVITE_DELETE",
    Intents.GUILD_VOICE_STATES: """
        VOICE_CHANNEL_EFFECT_SEND VOICE_STATE_UPDATE
    """,
    Intents.GUILD_PRESENCES: "PRESENCE_UPDATE",
    Intents.GUILD_MESSAGES: """
        MESSAGE_CREATE MESSAGE_UPDATE MESSAGE_DELETE MESSAGE_DELETE_BULK
    """,
    Intents.GUILD_MESSAGE_REACTIONS: """
        MESSAGE_REACTION_ADD MESSAGE_REACTION_REMOVE
        MESSAGE_REACTION_REMOVE_ALL MESSAGE_REACTION_REMOVE_EMOJI
    """,
    Intents.GUILD_MESSAGE_TYPING: "TYPING_START",
    Intents.DIRECT_MESSAGES: """
        MESSAGE_CREATE MESSAGE_UPDATE MESSAGE_DELETE CHANNEL_PINS_UPDATE
    """,
    Intents.DIRECT_MESSAGE_REACTIONS: """
        MESSAGE_REACTION_ADD MESSAGE_REACTION_REMOVE
        MESSAGE_REACTION_REMOVE_ALL MESSAGE_REACTION_REMOVE_EMOJI
    """,
    Intents.DIRECT_MESSAGE_TYPING: "TYPING_START",
    Intents.GUILD_SCHEDULED_EVENTS: """
        GUILD_SCHEDULED_EVENT_CREATE GUILD_SCHEDULED_EVENT_UPDATE
        GUILD_SCHEDULED_EVENT_DELETE GUILD_SCHEDULED_EVENT_USER_ADD
        GUILD_SCHEDULED_EVENT_USER_REMOVE
    """,
    Intents.AUTO_MODERATION_CONFIGURATION: """
        AUTO_MODERATION_RULE_CREATE AUTO_MODERATION_RULE_UPDATE
        AUTO_MODERATION_RULE_DELETE
    """,
    Intents.AUTO_MODERATION_EXECUTION: """
        AUTO_MODERATION_ACTION_EXECUTION
    """,
    Intents.GUILD_MESSAGE_POLLS: """
        MESSAGE_POLL_VOTE_ADD MESSAGE_POLL_VOTE_REMOVE
    """,
    Intents.DIRECT_MESSAGE_POLLS: """
        MESSAGE_POLL_VOTE_ADD MESSAGE_POLL_VOTE_REMOVE
    """,
}
"""The events of each intent, by Discord's names."""


def find_intents(event: str) -> Intents:
    """Returns the intents that bring an event. One of them is enough.

    `MESSAGE_CREATE` comes with `GUILD_MESSAGES` for servers, and with
    `DIRECT_MESSAGES` for direct messages.

    Args:
        event: Discord's name, such as `MESSAGE_CREATE`.

    Returns:
        No intents if the event always comes, such as `READY`, or if
        nobody knows it.
    """
    found = Intents(0)
    for intent, names in _BRINGS.items():
        if event in names.split():
            found |= intent
    return found
