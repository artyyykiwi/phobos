"""What a bot can do with the roles and channels of a server."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos import permissions as permissions_lib
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import overwrites
    from phobos.models.channels import thread_lists
    from phobos.models.channels import threads
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.sending import inputs


class GuildPlaceActions(connected.Server):
    """The methods of a server about its roles and channels."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def create_role(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        permissions: inputs.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        color: inputs.Maybe[int] = msgspec.UNSET,
        colors: inputs.Maybe[roles_lib.RoleColors] = msgspec.UNSET,
        hoist: inputs.Maybe[bool] = msgspec.UNSET,
        mentionable: inputs.Maybe[bool] = msgspec.UNSET,
        icon: inputs.Maybe[bytes | None] = msgspec.UNSET,
        unicode_emoji: inputs.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> roles_lib.Role:
        """Makes a role in this server. It starts at the bottom.

        The bot can only allow what it may do itself.

        The bot needs the permission MANAGE_ROLES.

        Args:
            name: Up to 100 characters.
            permissions: What it allows. Without this, the same as
                everyone may do. `Permissions(0)` allows nothing.
            color: The color of the names, such as `0xE74C3C`.
            colors: The same for two colors or three.
            hoist: Whether its people have a group of their own in the
                list.
            mentionable: Whether everyone can mention it.
            icon: The bytes of a picture next to the names. Needs the
                feature `ROLE_ICONS`.
            unicode_emoji: A normal emoji instead of a picture.
            reason: The text for the server's audit log.

        Raises:
            ValueError: `color` and `colors` are both there, or one of
                them is no color.
        """
        return await self._client.create_guild_role(
            self.id,
            name=name,
            permissions=permissions,
            color=color,
            colors=colors,
            hoist=hoist,
            mentionable=mentionable,
            icon=icon,
            unicode_emoji=unicode_emoji,
            reason=reason,
        )

    async def fetch_roles(self) -> list[roles_lib.Role]:
        """Returns all roles of this server."""
        return await self._client.get_guild_roles(self.id)

    async def move_roles(
        self,
        positions: Sequence[inputs.RolePosition],
        *,
        reason: str | None = None,
    ) -> list[roles_lib.Role]:
        """Moves roles up or down, and returns all roles.

        A higher role has more power. The bot can only move those below
        its own.

        The bot needs the permission MANAGE_ROLES.

        Args:
            positions: Where each role goes. The others stay in their
                order.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild_role_positions(
            self.id, positions=positions, reason=reason
        )

    async def create_channel(
        self,
        *,
        name: str,
        type: inputs.Maybe[channels_lib.ChannelType | None] = msgspec.UNSET,
        parent_id: inputs.Maybe[
            channels_lib.Channel | int | None
        ] = msgspec.UNSET,
        topic: inputs.Maybe[str | None] = msgspec.UNSET,
        position: inputs.Maybe[int | None] = msgspec.UNSET,
        permission_overwrites: inputs.Maybe[
            Sequence[overwrites.PermissionOverwrite] | None
        ] = msgspec.UNSET,
        nsfw: inputs.Maybe[bool | None] = msgspec.UNSET,
        rate_limit_per_user: inputs.Maybe[int | None] = msgspec.UNSET,
        bitrate: inputs.Maybe[int | None] = msgspec.UNSET,
        user_limit: inputs.Maybe[int | None] = msgspec.UNSET,
        rtc_region: inputs.Maybe[str | None] = msgspec.UNSET,
        video_quality_mode: inputs.Maybe[
            channels_lib.VideoQualityMode | None
        ] = msgspec.UNSET,
        default_auto_archive_duration: inputs.Maybe[
            threads.ThreadAutoArchiveDuration | None
        ] = msgspec.UNSET,
        default_thread_rate_limit_per_user: inputs.Maybe[
            int | None
        ] = msgspec.UNSET,
        available_tags: inputs.Maybe[
            Sequence[inputs.NewForumTag] | None
        ] = msgspec.UNSET,
        default_reaction_emoji: inputs.Maybe[
            channels_lib.DefaultReaction | None
        ] = msgspec.UNSET,
        default_sort_order: inputs.Maybe[
            channels_lib.ForumSortOrderType | None
        ] = msgspec.UNSET,
        default_forum_layout: inputs.Maybe[
            channels_lib.ForumLayoutType | None
        ] = msgspec.UNSET,
        flags: inputs.Maybe[channels_lib.ChannelFlags | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> channels_lib.Channel:
        """Makes a channel in this server.

        Discord ignores what does not fit the type of the channel. With
        `permission_overwrites`, the bot can only allow or forbid what
        it may do itself, and MANAGE_ROLES only if it has ADMINISTRATOR.

        The bot needs the permission MANAGE_CHANNELS.

        Args:
            name: Up to 100 characters.
            type: What kind of channel. Without it, one for text.
            parent_id: The category to put it in, or its ID.
            topic: What it is about: up to 1,024 characters, and up to
                4,096 in a forum.
            position: Its place in the list. 0 is at the top.
            permission_overwrites: What single roles or people may do
                here. `models.PermissionOverwrite` has `for_role` and
                `for_member`.
            nsfw: Whether it is only for adults.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            bitrate: The quality of the sound in bits per second, from
                8,000.
            user_limit: How many people can join the call. 0 means no
                limit.
            rtc_region: Where the call runs.
                `RESTClient.list_voice_regions` has the IDs. Without it,
                Discord chooses.
            video_quality_mode: How sharp cameras look.
            default_auto_archive_duration: How long new threads stay in
                the list when nobody writes.
            default_thread_rate_limit_per_user: The slow mode of new
                threads, in seconds.
            available_tags: The labels for posts in a forum, up to 20.
            default_reaction_emoji: The emoji on the button below each
                post in a forum. Write each ID as `models.Snowflake(5)`.
            default_sort_order: How a forum sorts its posts.
            default_forum_layout: Whether a forum shows a list or
                pictures.
            flags: Settings for a forum, such as that each post needs a
                label.
            reason: The text for the server's audit log.
        """
        return await self._client.create_guild_channel(
            self.id,
            name=name,
            type=type,
            parent_id=unique.find_optional_id(parent_id),
            topic=topic,
            position=position,
            permission_overwrites=permission_overwrites,
            nsfw=nsfw,
            rate_limit_per_user=rate_limit_per_user,
            bitrate=bitrate,
            user_limit=user_limit,
            rtc_region=rtc_region,
            video_quality_mode=video_quality_mode,
            default_auto_archive_duration=default_auto_archive_duration,
            default_thread_rate_limit_per_user=default_thread_rate_limit_per_user,
            available_tags=available_tags,
            default_reaction_emoji=default_reaction_emoji,
            default_sort_order=default_sort_order,
            default_forum_layout=default_forum_layout,
            flags=flags,
            reason=reason,
        )

    async def fetch_channels(self) -> list[channels_lib.Channel]:
        """Returns the channels of this server that the bot can see.

        Threads are not there. `fetch_active_threads` returns them.
        """
        return await self._client.get_guild_channels(self.id)

    async def move_channels(
        self,
        positions: Sequence[inputs.ChannelPosition],
        *,
        reason: str | None = None,
    ) -> None:
        """Moves channels up, down or into another category.

        Channels that are not in the list stay where they are. Discord
        refuses a list that moves two channels to another category. For
        `lock_permissions`, the bot needs MANAGE_ROLES too.

        The bot needs the permission MANAGE_CHANNELS.

        Args:
            positions: Where each channel goes.
            reason: The text for the server's audit log.
        """
        await self._client.modify_guild_channel_positions(
            self.id, positions=positions, reason=reason
        )

    async def fetch_active_threads(self) -> thread_lists.ThreadList:
        """Returns every thread of this server that is not put away.

        The newest comes first, and private threads are there too.
        """
        return await self._client.list_active_guild_threads(self.id)
