"""What kinds of messages there are, and what is special about one."""

import enum
from typing import Final

from phobos.models.basics import enums


class MessageType(enums.OpenEnum):
    """What a message is about.

    People and apps write only a few of these. Discord writes the others
    itself, for example when someone joins. Then `Message.content` is
    empty, or it holds one detail that somebody may have chosen, such as
    the new name of a channel. So look at the type before you read the
    text as a command.
    """

    DEFAULT = 0
    """Someone wrote it."""

    RECIPIENT_ADD = 1
    """Someone came into a group or a thread."""

    RECIPIENT_REMOVE = 2
    CALL = 3
    """Someone started a call. `Message.call` says who took part."""

    CHANNEL_NAME_CHANGE = 4
    """`Message.content` is the new name."""

    CHANNEL_ICON_CHANGE = 5
    CHANNEL_PINNED_MESSAGE = 6
    """`Message.message_reference` leads to the pinned message."""

    USER_JOIN = 7
    """Someone joined the server. If it is a bot, `Message.actor` is who
    added it.
    """

    GUILD_BOOST = 8
    GUILD_BOOST_TIER_1 = 9
    """A boost that took the server to level 1."""

    GUILD_BOOST_TIER_2 = 10
    GUILD_BOOST_TIER_3 = 11
    CHANNEL_FOLLOW_ADD = 12
    """This channel now gets the news of an announcement channel."""

    GUILD_DISCOVERY_DISQUALIFIED = 14
    """People can no longer find the server in Discord's own list."""

    GUILD_DISCOVERY_REQUALIFIED = 15
    GUILD_DISCOVERY_GRACE_PERIOD_INITIAL_WARNING = 16
    """The server must change something, or it leaves that list."""

    GUILD_DISCOVERY_GRACE_PERIOD_FINAL_WARNING = 17
    THREAD_CREATED = 18
    """`Message.message_reference` names the thread."""

    REPLY = 19
    CHAT_INPUT_COMMAND = 20
    """An app answered a slash command."""

    THREAD_STARTER_MESSAGE = 21
    """The first message of a thread. It is empty and only points to the
    message that the thread is about.
    """

    GUILD_INVITE_REMINDER = 22
    CONTEXT_MENU_COMMAND = 23
    """An app answered a command from a right click."""

    AUTO_MODERATION_ACTION = 24
    """A rule of the server stopped something. Only people who may
    manage messages can delete it.
    """

    ROLE_SUBSCRIPTION_PURCHASE = 25
    """See `Message.role_subscription_data`."""

    INTERACTION_PREMIUM_UPSELL = 26
    """An app offers something that costs money."""

    STAGE_START = 27
    STAGE_END = 28
    STAGE_SPEAKER = 29
    STAGE_TOPIC = 31
    GUILD_APPLICATION_PREMIUM_SUBSCRIPTION = 32
    """Someone pays for an app, for the whole server."""

    GUILD_INCIDENT_ALERT_MODE_ENABLED = 36
    """The server protects itself, such as with a stop for invites."""

    GUILD_INCIDENT_ALERT_MODE_DISABLED = 37
    GUILD_INCIDENT_REPORT_RAID = 38
    GUILD_INCIDENT_REPORT_FALSE_ALARM = 39
    PURCHASE_NOTIFICATION = 44
    """See `Message.purchase_notification`."""

    POLL_RESULT = 46
    """A poll is over. See `Embed.poll_result`."""

    HD_STREAMING_UPGRADED = 55
    """Discord does not explain this one."""

    @property
    def is_deletable(self) -> bool:
        """Whether Discord lets anyone delete such a message.

        A type that is newer than Phobos counts as deletable.
        """
        return self not in _PERMANENT


_PERMANENT: Final = frozenset(
    {
        MessageType.RECIPIENT_ADD,
        MessageType.RECIPIENT_REMOVE,
        MessageType.CALL,
        MessageType.CHANNEL_NAME_CHANGE,
        MessageType.CHANNEL_ICON_CHANGE,
        MessageType.THREAD_STARTER_MESSAGE,
    }
)


class MessageFlags(enum.IntFlag):
    """What is special about a message."""

    CROSSPOSTED = 1 << 0
    """It was published. Channels that follow this one got a copy."""

    IS_CROSSPOST = 1 << 1
    """It is such a copy, and comes from another channel."""

    SUPPRESS_EMBEDS = 1 << 2
    """Discord shows no embeds, also not for links."""

    SOURCE_MESSAGE_DELETED = 1 << 3
    """It is a copy, and the original is gone."""

    URGENT = 1 << 4
    """It comes from Discord itself and is important."""

    HAS_THREAD = 1 << 5
    """A thread belongs to it, with the same ID."""

    EPHEMERAL = 1 << 6
    """Only one person sees it. See `Message.is_private`."""

    LOADING = 1 << 7
    """An app still thinks about its answer."""

    FAILED_TO_MENTION_SOME_ROLES_IN_THREAD = 1 << 8
    """Discord could not add everyone with a role to the thread."""

    SUPPRESS_NOTIFICATIONS = 1 << 12
    """It came without a sound or a notification."""

    IS_VOICE_MESSAGE = 1 << 13
    HAS_SNAPSHOT = 1 << 14
    """It forwards another message. See `Message.message_snapshots`."""

    IS_COMPONENTS_V2 = 1 << 15
    """It is a layout. All of it is in `components`."""
