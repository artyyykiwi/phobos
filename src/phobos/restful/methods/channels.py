"""The calls about channels and who may do what in them."""

from collections.abc import Sequence

import msgspec

from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import values


class ChannelMethods(base.Caller):
    """The calls about channels and who may do what in them."""

    async def get_channel(self, channel_id: int) -> models.Channel:
        """Returns a channel or a thread.

        For a thread, the bot's own membership is in it too.
        """
        return await self._ask(
            models.Channel, "GET", f"/channels/{values.number(channel_id)}"
        )

    async def get_guild_channels(self, guild_id: int) -> list[models.Channel]:
        """Returns the channels of a server that the bot can see.

        Threads are not there. `list_active_guild_threads` returns them.
        """
        return await self._ask(
            list[models.Channel],
            "GET",
            f"/guilds/{values.number(guild_id)}/channels",
        )

    async def create_guild_channel(
        self,
        guild_id: int,
        *,
        name: str,
        type: models.Maybe[models.ChannelType | None] = msgspec.UNSET,
        parent_id: models.Maybe[int | None] = msgspec.UNSET,
        topic: models.Maybe[str | None] = msgspec.UNSET,
        position: models.Maybe[int | None] = msgspec.UNSET,
        permission_overwrites: models.Maybe[
            Sequence[models.PermissionOverwrite] | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool | None] = msgspec.UNSET,
        rate_limit_per_user: models.Maybe[int | None] = msgspec.UNSET,
        bitrate: models.Maybe[int | None] = msgspec.UNSET,
        user_limit: models.Maybe[int | None] = msgspec.UNSET,
        rtc_region: models.Maybe[str | None] = msgspec.UNSET,
        video_quality_mode: models.Maybe[
            models.VideoQualityMode | None
        ] = msgspec.UNSET,
        default_auto_archive_duration: models.Maybe[
            models.ThreadAutoArchiveDuration | None
        ] = msgspec.UNSET,
        default_thread_rate_limit_per_user: models.Maybe[
            int | None
        ] = msgspec.UNSET,
        available_tags: models.Maybe[
            Sequence[models.NewForumTag] | None
        ] = msgspec.UNSET,
        default_reaction_emoji: models.Maybe[
            models.DefaultReaction | None
        ] = msgspec.UNSET,
        default_sort_order: models.Maybe[
            models.ForumSortOrderType | None
        ] = msgspec.UNSET,
        default_forum_layout: models.Maybe[
            models.ForumLayoutType | None
        ] = msgspec.UNSET,
        flags: models.Maybe[models.ChannelFlags | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Channel:
        """Makes a channel in a server.

        Discord ignores what does not fit the type of the channel. With
        `permission_overwrites`, the bot can only allow or forbid what
        it may do itself, and MANAGE_ROLES only if it has ADMINISTRATOR.

        The bot needs the permission MANAGE_CHANNELS.

        Args:
            guild_id: The server.
            name: Up to 100 characters.
            type: What kind of channel. Without it, one for text.
            parent_id: The category to put it in.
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
            rtc_region: Where the call runs. `list_voice_regions` has
                the IDs. Without it, Discord chooses.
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
        return await self._ask(
            models.Channel,
            "POST",
            f"/guilds/{values.number(guild_id)}/channels",
            json=values.given(
                name=name,
                type=type,
                parent_id=values.snowflake(parent_id),
                topic=topic,
                position=position,
                permission_overwrites=values.overwrites(permission_overwrites),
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
            ),
            reason=reason,
        )

    async def modify_channel(
        self,
        channel_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        type: models.Maybe[models.ChannelType] = msgspec.UNSET,
        parent_id: models.Maybe[int | None] = msgspec.UNSET,
        topic: models.Maybe[str | None] = msgspec.UNSET,
        position: models.Maybe[int | None] = msgspec.UNSET,
        permission_overwrites: models.Maybe[
            Sequence[models.PermissionOverwrite] | None
        ] = msgspec.UNSET,
        nsfw: models.Maybe[bool | None] = msgspec.UNSET,
        rate_limit_per_user: models.Maybe[int | None] = msgspec.UNSET,
        bitrate: models.Maybe[int | None] = msgspec.UNSET,
        user_limit: models.Maybe[int | None] = msgspec.UNSET,
        rtc_region: models.Maybe[str | None] = msgspec.UNSET,
        video_quality_mode: models.Maybe[
            models.VideoQualityMode | None
        ] = msgspec.UNSET,
        default_auto_archive_duration: models.Maybe[
            models.ThreadAutoArchiveDuration | None
        ] = msgspec.UNSET,
        default_thread_rate_limit_per_user: models.Maybe[int] = msgspec.UNSET,
        available_tags: models.Maybe[
            Sequence[models.ForumTag | models.NewForumTag]
        ] = msgspec.UNSET,
        default_reaction_emoji: models.Maybe[
            models.DefaultReaction | None
        ] = msgspec.UNSET,
        default_sort_order: models.Maybe[
            models.ForumSortOrderType | None
        ] = msgspec.UNSET,
        default_forum_layout: models.Maybe[
            models.ForumLayoutType
        ] = msgspec.UNSET,
        flags: models.Maybe[models.ChannelFlags] = msgspec.UNSET,
        archived: models.Maybe[bool] = msgspec.UNSET,
        locked: models.Maybe[bool] = msgspec.UNSET,
        invitable: models.Maybe[bool] = msgspec.UNSET,
        auto_archive_duration: models.Maybe[
            models.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        applied_tags: models.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Channel:
        """Changes a channel or a thread.

        What you leave out stays as it is. The bot needs the permission
        MANAGE_CHANNELS, for a thread MANAGE_THREADS, and MANAGE_ROLES
        too for `permission_overwrites`. To open a thread again that is
        not locked, SEND_MESSAGES_IN_THREADS is enough.

        Args:
            channel_id: The channel.
            name: Up to 100 characters.
            type: Turns a text channel into one for announcements, or
                back.
            parent_id: The category to move it to. None takes it out.
            topic: What it is about: up to 1,024 characters, and up to
                4,096 in a forum.
            position: Its place in the list. 0 is at the top.
            permission_overwrites: What single roles or people may do
                here. This replaces the whole list.
                `models.PermissionOverwrite` has `for_role` and
                `for_member`.
            nsfw: Whether it is only for adults.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600. 0 turns it off.
            bitrate: The quality of the sound in bits per second, from
                8,000.
            user_limit: How many people can join the call. 0 means no
                limit.
            rtc_region: Where the call runs. `list_voice_regions` has
                the IDs. With None, Discord chooses.
            video_quality_mode: How sharp cameras look.
            default_auto_archive_duration: How long new threads stay in
                the list when nobody writes.
            default_thread_rate_limit_per_user: The slow mode of new
                threads, in seconds. Old threads keep theirs.
            available_tags: The labels for posts in a forum, up to 20.
                This replaces the whole list, so put the old ones in it
                too.
            default_reaction_emoji: The emoji on the button below each
                post in a forum. Write each ID as `models.Snowflake(5)`.
            default_sort_order: How a forum sorts its posts.
            default_forum_layout: Whether a forum shows a list or
                pictures.
            flags: All settings of the forum or the post together, also
                the old ones.
            archived: Only for a thread: whether it is put away.
            locked: Only for a thread: whether only moderators can open
                it again.
            invitable: Only for a private thread: whether everyone in it
                can add people.
            auto_archive_duration: Only for a thread: how long it stays
                in the list when nobody writes.
            applied_tags: Only for a post in a forum: the IDs of its
                labels, up to 5.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.Channel,
            "PATCH",
            f"/channels/{values.number(channel_id)}",
            json=values.given(
                name=name,
                type=type,
                parent_id=values.snowflake(parent_id),
                topic=topic,
                position=position,
                permission_overwrites=values.overwrites(permission_overwrites),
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
                archived=archived,
                locked=locked,
                invitable=invitable,
                auto_archive_duration=auto_archive_duration,
                applied_tags=values.snowflakes(applied_tags),
            ),
            reason=reason,
        )

    async def delete_channel(
        self, channel_id: int, *, reason: str | None = None
    ) -> models.Channel:
        """Deletes a channel or a thread for good.

        Nobody can bring it back, and its messages are gone too. The
        channels in a category stay. A channel for direct messages is
        only closed.

        The bot needs the permission MANAGE_CHANNELS, or MANAGE_THREADS
        for a thread.
        """
        return await self._ask(
            models.Channel,
            "DELETE",
            f"/channels/{values.number(channel_id)}",
            reason=reason,
        )

    async def modify_guild_channel_positions(
        self,
        guild_id: int,
        *,
        positions: Sequence[models.ChannelPosition],
        reason: str | None = None,
    ) -> None:
        """Moves channels up, down or into another category.

        Channels that are not in the list stay where they are. Discord
        refuses a list that moves two channels to another category. For
        `lock_permissions`, the bot needs MANAGE_ROLES too.

        The bot needs the permission MANAGE_CHANNELS.

        Args:
            guild_id: The server.
            positions: Where each channel goes.
            reason: The text for the server's audit log.
        """
        await self.request(
            "PATCH",
            f"/guilds/{values.number(guild_id)}/channels",
            json=positions,
            reason=reason,
        )

    async def edit_channel_permissions(
        self,
        channel_id: int,
        overwrite_id: int,
        *,
        type: models.PermissionOverwriteType,
        allow: models.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        deny: models.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Sets what a role or a person may do in a channel.

        It replaces the old exception for them, if there was one. The
        bot can only allow or forbid what it may do itself.

        The bot needs the permission MANAGE_ROLES.

        Args:
            channel_id: The channel.
            overwrite_id: The role or the person.
            type: Whether the ID is a role or a person.
            allow: What they may do. Without it, nothing extra.
            deny: What they may not do. Without it, nothing is
                forbidden.
            reason: The text for the server's audit log.
        """
        await self.request(
            "PUT",
            f"/channels/{values.number(channel_id)}"
            f"/permissions/{values.number(overwrite_id)}",
            json=values.given(
                type=type,
                allow=values.permissions(allow),
                deny=values.permissions(deny),
            ),
            reason=reason,
        )

    async def delete_channel_permission(
        self, channel_id: int, overwrite_id: int, *, reason: str | None = None
    ) -> None:
        """Removes the exception for a role or a person in a channel.

        The bot needs the permission MANAGE_ROLES.
        """
        await self.request(
            "DELETE",
            f"/channels/{values.number(channel_id)}"
            f"/permissions/{values.number(overwrite_id)}",
            reason=reason,
        )

    async def get_channel_role_permissions(
        self,
        channel_id: int,
        role_id: int,
        *,
        implicit: models.Maybe[bool] = msgspec.UNSET,
    ) -> permissions_lib.Permissions:
        """Returns what a role may do in a channel.

        What everyone may do is in it too. `fetch_permissions` does the
        same for a person. For a call or a stage, the bot needs CONNECT
        too.

        The bot needs the permission VIEW_CHANNEL.

        Args:
            channel_id: The channel.
            role_id: The role.
            implicit: Whether to leave out what is useless, because the
                role cannot see or join the channel. It is True without
                this.
        """
        return (
            await self._ask(
                models.ComputedPermissions,
                "GET",
                f"/channels/{values.number(channel_id)}"
                f"/permissions/role/{values.number(role_id)}",
                query=values.given(implicit=implicit),
            )
        ).permissions

    async def follow_announcement_channel(
        self,
        channel_id: int,
        *,
        webhook_channel_id: int,
        reason: str | None = None,
    ) -> models.FollowedChannel:
        """Sends the news of a channel to another channel too.

        The bot needs the permission MANAGE_WEBHOOKS in the channel that
        gets the news.

        Args:
            channel_id: The channel.
            webhook_channel_id: The channel that gets the news.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.FollowedChannel,
            "POST",
            f"/channels/{values.number(channel_id)}/followers",
            json=values.given(
                webhook_channel_id=values.snowflake(webhook_channel_id)
            ),
            reason=reason,
        )

    async def set_voice_channel_status(
        self, channel_id: int, *, status: str | None, reason: str | None = None
    ) -> None:
        """Sets the line of text below a voice channel.

        While the bot is not in the call, it needs MANAGE_CHANNELS too.

        The bot needs the permission SET_VOICE_CHANNEL_STATUS.

        Args:
            channel_id: The channel.
            status: Up to 500 characters. None removes the text.
            reason: The text for the server's audit log.
        """
        await self.request(
            "PUT",
            f"/channels/{values.number(channel_id)}/voice-status",
            json=values.given(status=status),
            reason=reason,
        )
