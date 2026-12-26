"""Copies of servers, from which people make new ones."""

import datetime

from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import locales
from phobos.models.basics import snowflakes
from phobos.models.channels import channels as channels_lib
from phobos.models.channels import overwrites
from phobos.models.channels import threads
from phobos.models.expressions import emojis
from phobos.models.guilds import guilds
from phobos.models.guilds import roles as roles_lib
from phobos.models.guilds import template_actions
from phobos.models.users import users


class GuildTemplateChannelTag(base.Model, frozen=True, kw_only=True):
    """A label for the posts in a forum of a template."""

    id: int | None = None
    name: str = ""
    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one."""

    moderated: bool | None = None
    """Whether only moderators can use it."""

    @property
    def emoji(self) -> emojis.PartialEmoji | None:
        """The emoji to show. None if nobody chose one."""
        if self.emoji_id is None and self.emoji_name is None:
            return None
        return emojis.PartialEmoji(id=self.emoji_id, name=self.emoji_name)


class GuildTemplateChannel(base.Model, frozen=True, kw_only=True):
    """A channel that a template makes.

    It has only settings, and no messages. Discord may also fill fields
    that this type of channel does not use.
    """

    id: int | None = None
    """Not a real ID. Other channels name it as their `parent_id`."""

    type: channels_lib.ChannelType = channels_lib.ChannelType.GUILD_TEXT
    name: str | None = None
    position: int | None = None
    topic: str | None = None
    bitrate: int | None = None
    """In bits per second."""

    user_limit: int | None = None
    """How many people can be in the voice channel. 0 means no limit."""

    nsfw: bool = False
    rate_limit_per_user: int | None = None
    """How many seconds people wait between two messages."""

    parent_id: snowflakes.Snowflake | None = None
    permission_overwrites: tuple[overwrites.PermissionOverwrite, ...] = ()
    default_auto_archive_duration: threads.ThreadAutoArchiveDuration | None = (
        None
    )
    """After how many quiet minutes a new thread is put away."""

    default_thread_rate_limit_per_user: int | None = None
    """How many seconds people wait between two messages in a new
    thread.
    """

    available_tags: tuple[GuildTemplateChannelTag, ...] | None = None
    """The tags of a forum. None for other channels."""

    template: str = ""
    """Discord does not document what this is."""

    default_reaction_emoji: channels_lib.DefaultReaction | None = None
    default_sort_order: channels_lib.ForumSortOrderType | None = None
    default_forum_layout: channels_lib.ForumLayoutType | None = None
    default_tag_setting: channels_lib.ThreadSearchTagSetting | None = None
    theme_color: int | None = None


class GuildTemplateSnapshot(base.Model, frozen=True, kw_only=True):
    """What a new server gets from a template.

    The IDs in it are not real. They only connect the parts, so the
    channel with the ID 2 is the one that `system_channel_id` calls 2.
    """

    name: str = ""
    description: str | None = None
    icon_hash: str | None = None
    region: str | None = None
    """Old. Every voice channel has a region of its own now."""

    preferred_locale: locales.Locale | None = None
    verification_level: guilds.VerificationLevel | None = None
    default_message_notifications: (
        guilds.DefaultMessageNotificationLevel | None
    ) = None
    explicit_content_filter: guilds.ExplicitContentFilterLevel | None = None
    afk_channel_id: snowflakes.Snowflake | None = None
    afk_timeout: int | None = None
    """How many seconds someone may do nothing in a voice channel."""

    system_channel_id: snowflakes.Snowflake | None = None
    system_channel_flags: guilds.SystemChannelFlags = (
        guilds.SystemChannelFlags(0)
    )
    roles: tuple[roles_lib.Role, ...] = ()
    """The role with the ID 0 is the one that everyone has. Discord does
    not send a `position` here, so it is always 0.
    """

    channels: tuple[GuildTemplateChannel, ...] = ()

    def __post_init__(self) -> None:
        """Says that the roles belong to no server."""
        connected.move(self.roles, None)


class GuildTemplate(
    template_actions.GuildTemplateActions,
    base.Model,
    frozen=True,
    kw_only=True,
):
    """A copy of a server without its people and messages."""

    code: str = ""
    """What stands in place of an ID, and at the end of the link."""

    name: str = ""
    description: str | None = None
    usage_count: int = 0
    """How many servers people made from it."""

    creator_id: snowflakes.Snowflake | None = None
    creator: users.User | None = None
    created_at: datetime.datetime | None = None
    updated_at: datetime.datetime | None = None
    """When someone last copied the server again."""

    source_guild_id: snowflakes.Snowflake | None = None
    """The real server behind the copy."""

    serialized_source_guild: GuildTemplateSnapshot | None = None
    """The copy itself."""

    is_dirty: bool | None = None
    """Whether the server has changed since then. Discord does not
    explain what None means.
    """

    @property
    def url(self) -> str:
        """The link that makes a new server from it."""
        return f"https://discord.new/{self.code}"
