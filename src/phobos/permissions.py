"""What people and bots may do in a server."""

from collections.abc import Mapping
import enum
from typing import Final


class Permissions(enum.IntFlag):
    """Permissions. Join them with `|`."""

    CREATE_INSTANT_INVITE = 1 << 0
    KICK_MEMBERS = 1 << 1
    BAN_MEMBERS = 1 << 2
    ADMINISTRATOR = 1 << 3
    MANAGE_CHANNELS = 1 << 4
    MANAGE_GUILD = 1 << 5
    ADD_REACTIONS = 1 << 6
    VIEW_AUDIT_LOG = 1 << 7
    PRIORITY_SPEAKER = 1 << 8
    STREAM = 1 << 9
    VIEW_CHANNEL = 1 << 10
    SEND_MESSAGES = 1 << 11
    SEND_TTS_MESSAGES = 1 << 12
    MANAGE_MESSAGES = 1 << 13
    EMBED_LINKS = 1 << 14
    ATTACH_FILES = 1 << 15
    READ_MESSAGE_HISTORY = 1 << 16
    MENTION_EVERYONE = 1 << 17
    USE_EXTERNAL_EMOJIS = 1 << 18
    VIEW_GUILD_INSIGHTS = 1 << 19
    CONNECT = 1 << 20
    SPEAK = 1 << 21
    MUTE_MEMBERS = 1 << 22
    DEAFEN_MEMBERS = 1 << 23
    MOVE_MEMBERS = 1 << 24
    USE_VAD = 1 << 25
    CHANGE_NICKNAME = 1 << 26
    MANAGE_NICKNAMES = 1 << 27
    MANAGE_ROLES = 1 << 28
    MANAGE_WEBHOOKS = 1 << 29
    MANAGE_GUILD_EXPRESSIONS = 1 << 30
    USE_APPLICATION_COMMANDS = 1 << 31
    REQUEST_TO_SPEAK = 1 << 32
    MANAGE_EVENTS = 1 << 33
    MANAGE_THREADS = 1 << 34
    CREATE_PUBLIC_THREADS = 1 << 35
    CREATE_PRIVATE_THREADS = 1 << 36
    USE_EXTERNAL_STICKERS = 1 << 37
    SEND_MESSAGES_IN_THREADS = 1 << 38
    USE_EMBEDDED_ACTIVITIES = 1 << 39
    MODERATE_MEMBERS = 1 << 40
    VIEW_CREATOR_MONETIZATION_ANALYTICS = 1 << 41
    USE_SOUNDBOARD = 1 << 42
    CREATE_GUILD_EXPRESSIONS = 1 << 43
    CREATE_EVENTS = 1 << 44
    USE_EXTERNAL_SOUNDS = 1 << 45
    SEND_VOICE_MESSAGES = 1 << 46
    SET_VOICE_CHANNEL_STATUS = 1 << 48
    SEND_POLLS = 1 << 49
    USE_EXTERNAL_APPS = 1 << 50
    PIN_MESSAGES = 1 << 51
    BYPASS_SLOWMODE = 1 << 52

    def allows(self, needed: "Permissions") -> bool:
        """Checks for all of `needed`. Administrators may do everything.

        Args:
            needed: One permission, or several joined with `|`.
        """
        return bool(self & Permissions.ADMINISTRATOR) or needed in self

    def titles(self) -> list[str]:
        """Returns names for people, such as `Ban Members`.

        Discord's app shows the same names, so people find the switch.
        """
        return [
            _TITLES.get(flag) or (flag.name or "").replace("_", " ").title()
            for flag in self
        ]


_TITLES: Final[Mapping[Permissions, str]] = {
    Permissions.CREATE_INSTANT_INVITE: "Create Invite",
    Permissions.MANAGE_GUILD: "Manage Server",
    Permissions.STREAM: "Video",
    Permissions.SEND_TTS_MESSAGES: "Send Text-to-Speech Messages",
    Permissions.MENTION_EVERYONE: "Mention @everyone, @here, and All Roles",
    Permissions.USE_EXTERNAL_EMOJIS: "Use External Emoji",
    Permissions.VIEW_GUILD_INSIGHTS: "View Server Insights",
    Permissions.USE_VAD: "Use Voice Activity",
    Permissions.MANAGE_GUILD_EXPRESSIONS: "Manage Expressions",
    Permissions.MODERATE_MEMBERS: "Timeout Members",
    Permissions.CREATE_GUILD_EXPRESSIONS: "Create Expressions",
    Permissions.SEND_POLLS: "Create Polls",
}
"""Names that differ from those in Discord's API.

They are from its reference and from its help pages, such as "Channel
Permissions Settings 101". It does not document a few others.
"""
