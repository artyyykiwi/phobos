"""Places for messages and voice."""

import datetime
import enum
from typing import Final, Self

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import threads
from phobos.models.expressions import emojis
from phobos.models.users import users

_NOTHING: Final = permissions_lib.Permissions(0)


class ChannelType(enums.OpenEnum):
    """What kind of channel it is."""

    GUILD_TEXT = 0
    DM = 1
    """Direct messages with one person."""

    GUILD_VOICE = 2
    GROUP_DM = 3
    """Direct messages between several people."""

    GUILD_CATEGORY = 4
    """A heading for up to 50 other channels."""

    GUILD_ANNOUNCEMENT = 5
    """News. Other servers can follow it."""

    ANNOUNCEMENT_THREAD = 10
    """A thread in a `GUILD_ANNOUNCEMENT` channel."""

    PUBLIC_THREAD = 11
    """A thread that is open to everyone, or a post in a forum."""

    PRIVATE_THREAD = 12
    """A thread for invited people, and for those with the right to
    manage threads.
    """

    GUILD_STAGE_VOICE = 13
    """A stage, where a few people speak to many."""

    GUILD_DIRECTORY = 14
    """The list of servers in a hub for students."""

    GUILD_FORUM = 15
    """It has no messages, only threads, which are its posts."""

    GUILD_MEDIA = 16
    """A forum for pictures and videos. Discord still works on it."""


class ChannelFlags(enum.IntFlag):
    """Switches of a channel or a thread."""

    PINNED = 1 << 1
    """This post is at the top of its forum."""

    REQUIRE_TAG = 1 << 4
    """Every new post in this forum needs a tag."""

    HIDE_MEDIA_DOWNLOAD_OPTIONS = 1 << 15
    """Only for a `GUILD_MEDIA` channel."""

    CHANNEL_OBFUSCATED = 1 << 17
    """The bot may not see this channel. See `Channel.is_hidden`."""

    IS_SPOILER_CHANNEL = 1 << 21
    """People have to agree before they see what is inside."""


class VideoQualityMode(enums.OpenEnum):
    """How sharp the cameras in a voice channel are."""

    AUTO = 1
    """Discord decides."""

    FULL = 2
    """720p."""


class ForumSortOrderType(enums.OpenEnum):
    """What decides which post in a forum comes first."""

    LATEST_ACTIVITY = 0
    CREATION_DATE = 1
    """The newest post comes first."""


class ForumLayoutType(enums.OpenEnum):
    """How a forum shows its posts."""

    NOT_SET = 0
    """Nobody chose one."""

    LIST_VIEW = 1
    GALLERY_VIEW = 2
    """As large tiles."""


class ThreadSearchTagSetting(enums.OpenTextEnum):
    """Which posts someone finds who looks for several tags."""

    MATCH_ALL = "match_all"
    """Only posts with every one of the tags."""

    MATCH_SOME = "match_some"
    """Posts with at least one of the tags."""


class PermissionOverwriteType(enums.OpenEnum):
    """Whom an exception in a channel is for."""

    ROLE = 0
    MEMBER = 1


class PermissionOverwrite(base.Model, frozen=True, kw_only=True):
    """An exception: what a role or a person may do in one channel."""

    id: snowflakes.Snowflake
    """The role or the person, as `type` says. The ID of the server is
    the role that everyone has.
    """

    type: PermissionOverwriteType | None = None
    allow: permissions_lib.Permissions = permissions_lib.Permissions(0)
    deny: permissions_lib.Permissions = permissions_lib.Permissions(0)

    @classmethod
    def for_role(
        cls,
        role_id: int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for a role, or for everyone.

        Args:
            role_id: The role. The ID of the server means everyone.
            allow: What the role may do here.
            deny: What it may not do here.
        """
        return cls(
            id=snowflakes.Snowflake(role_id),
            type=PermissionOverwriteType.ROLE,
            allow=allow,
            deny=deny,
        )

    @classmethod
    def for_member(
        cls,
        user_id: int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for one person.

        Args:
            user_id: The person.
            allow: What they may do here.
            deny: What they may not do here.
        """
        return cls(
            id=snowflakes.Snowflake(user_id),
            type=PermissionOverwriteType.MEMBER,
            allow=allow,
            deny=deny,
        )


class ComputedPermissions(base.Model, frozen=True, kw_only=True):
    """What a person or a role may do, with everything counted."""

    permissions: permissions_lib.Permissions = permissions_lib.Permissions(0)


class DefaultReaction(base.Model, frozen=True, kw_only=True):
    """The emoji on the reaction button of every post in a forum."""

    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one. Then there is no ID."""

    @property
    def emoji(self) -> emojis.PartialEmoji | None:
        """The emoji to show. None if nobody chose one."""
        if self.emoji_id is None and self.emoji_name is None:
            return None
        return emojis.PartialEmoji(id=self.emoji_id, name=self.emoji_name)


class ForumTag(unique.Unique, frozen=True, kw_only=True):
    """A label for the posts in a forum."""

    name: str = ""
    moderated: bool = False
    """Whether only those with the right to manage threads can add it to
    a post, or remove it.
    """

    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one. Then there is no ID."""

    @property
    def emoji(self) -> emojis.PartialEmoji | None:
        """The emoji to show. None if nobody chose one."""
        if self.emoji_id is None and self.emoji_name is None:
            return None
        return emojis.PartialEmoji(id=self.emoji_id, name=self.emoji_name)


class FollowedChannel(base.Model, frozen=True, kw_only=True):
    """What Discord answers when a channel starts to follow another."""

    channel_id: snowflakes.Snowflake | None = None
    """The channel with the news, not the one that follows it."""

    webhook_id: snowflakes.Snowflake | None = None
    """The new webhook that brings the messages over."""


class Channel(unique.Unique, frozen=True, kw_only=True):
    """A place for messages or voice. A thread is a channel too.

    Each type of channel fills only some of the fields.
    """

    type: ChannelType = ChannelType.GUILD_TEXT
    name: str | None = None
    """Direct messages with one person have none. If `is_hidden` is
    true, this is not the real name.
    """

    guild_id: snowflakes.Snowflake | None = None
    """None for direct messages, and sometimes in an event about the
    whole server.
    """

    parent_id: snowflakes.Snowflake | None = None
    """The category. For a thread, the channel that it belongs to."""

    topic: str | None = None
    position: int = 0
    """Channels with the same number are in the order of their IDs."""

    permission_overwrites: tuple[PermissionOverwrite, ...] = ()
    """A thread has none. It takes those of its channel."""

    nsfw: bool | None = None
    """Whether it is only for adults. None for a thread, which is always
    like its channel.
    """

    last_message_id: snowflakes.Snowflake | None = None
    """The newest message, or the newest post in a forum. It may be
    deleted already.
    """

    last_pin_timestamp: datetime.datetime | None = None
    """The time of the newest pin. None if there is no pin."""

    rate_limit_per_user: int | None = None
    """Slow mode: the seconds that people wait after each message. Bots
    do not have to.
    """

    flags: ChannelFlags = ChannelFlags(0)

    bitrate: int | None = None
    """The quality of the sound, in bits per second."""

    user_limit: int | None = None
    """How many people fit into the voice channel. 0 means no limit."""

    rtc_region: str | None = None
    """The voice region. None means that Discord chooses one."""

    video_quality_mode: VideoQualityMode = VideoQualityMode.AUTO
    recipients: tuple[users.User, ...] = ()
    """The people in the direct messages."""

    icon: str | None = None
    """The name of the picture of a group. Discord does not say where it
    keeps the file.
    """

    owner_id: snowflakes.Snowflake | None = None
    """Who started the group or the thread."""

    application_id: snowflakes.Snowflake | None = None
    """The app that started the group."""

    managed: bool = False
    """Whether an app looks after the group."""

    thread_metadata: threads.ThreadMetadata | None = None
    member: threads.ThreadMember | None = None
    """The bot itself, if it is in the thread and Discord says so."""

    message_count: int | None = None
    """How many messages are in the thread, without the first one. For a
    thread from before July 2022, more than 50 is not exact.
    """

    total_message_sent: int | None = None
    """Like `message_count`, but it also counts deleted messages."""

    member_count: int | None = None
    """About how many people are in the thread. It stops at 50."""

    applied_tags: tuple[snowflakes.Snowflake, ...] = ()
    """The tags of this post. The forum has them in `available_tags`."""

    available_tags: tuple[ForumTag, ...] = ()
    """The tags that people can give to a post in this forum."""

    default_auto_archive_duration: threads.ThreadAutoArchiveDuration | None = (
        None
    )
    """What Discord's app picks when a person starts a thread. For a
    bot, Discord does not use it.
    """

    default_thread_rate_limit_per_user: int | None = None
    """Slow mode for new threads, in seconds. Old ones keep theirs."""

    default_reaction_emoji: DefaultReaction | None = None
    default_sort_order: ForumSortOrderType | None = None
    """None means that nobody chose one."""

    default_forum_layout: ForumLayoutType | None = None
    default_tag_setting: ThreadSearchTagSetting | None = None

    permissions: permissions_lib.Permissions | None = None
    """What the person behind an interaction may do here. Only channels
    that come with an interaction have it. Without `VIEW_CHANNEL`, the
    other rights count for nothing.
    """

    app_permissions: permissions_lib.Permissions | None = None
    """The same for the bot itself."""

    @property
    def is_hidden(self) -> bool:
        """Whether the bot may not see this channel.

        Then only `id`, `type`, `position` and `parent_id` are real. The
        name is `___hidden___`, but a real channel can have that name
        too. The answer to a REST call leaves out hidden channels.
        """
        return ChannelFlags.CHANNEL_OBFUSCATED in self.flags

    @property
    def is_thread(self) -> bool:
        """Whether this is a thread, or a post in a forum."""
        return self.type in (
            ChannelType.ANNOUNCEMENT_THREAD,
            ChannelType.PUBLIC_THREAD,
            ChannelType.PRIVATE_THREAD,
        )

    @property
    def mention(self) -> str:
        """Text that becomes a link to this channel in a message."""
        return f"<#{int(self.id)}>"
