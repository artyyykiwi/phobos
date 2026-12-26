"""What a bot can do with a channel."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import message_place
from phobos.models.channels import overwrites
from phobos.models.channels import thread_actions
from phobos.models.guilds import member_actions
from phobos.models.guilds import roles as roles_lib

if TYPE_CHECKING:
    from phobos import permissions as permissions_lib
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import stages
    from phobos.models.channels import threads
    from phobos.models.channels import webhooks
    from phobos.models.expressions import sounds as sounds_lib
    from phobos.models.guilds import invites
    from phobos.models.guilds import members as members_lib
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs
    from phobos.models.users import users as users_lib


class ChannelActions(
    message_place.MessagePlaceActions, thread_actions.ThreadActions
):
    """The methods of a channel or a thread."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def fetch(self) -> channels_lib.Channel:
        """Asks Discord for this channel as it is now."""
        return await self._client.get_channel(self.id)

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        type: inputs.Maybe[channels_lib.ChannelType] = msgspec.UNSET,
        parent_id: inputs.Maybe[int | None] = msgspec.UNSET,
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
        default_thread_rate_limit_per_user: inputs.Maybe[int] = msgspec.UNSET,
        available_tags: inputs.Maybe[
            Sequence[channels_lib.ForumTag | inputs.NewForumTag]
        ] = msgspec.UNSET,
        default_reaction_emoji: inputs.Maybe[
            channels_lib.DefaultReaction | None
        ] = msgspec.UNSET,
        default_sort_order: inputs.Maybe[
            channels_lib.ForumSortOrderType | None
        ] = msgspec.UNSET,
        default_forum_layout: inputs.Maybe[
            channels_lib.ForumLayoutType
        ] = msgspec.UNSET,
        flags: inputs.Maybe[channels_lib.ChannelFlags] = msgspec.UNSET,
        archived: inputs.Maybe[bool] = msgspec.UNSET,
        locked: inputs.Maybe[bool] = msgspec.UNSET,
        invitable: inputs.Maybe[bool] = msgspec.UNSET,
        auto_archive_duration: inputs.Maybe[
            threads.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        applied_tags: inputs.Maybe[
            Sequence[channels_lib.ForumTag | int]
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> channels_lib.Channel:
        """Changes this channel or thread.

        What you leave out stays as it is. The bot needs the permission
        MANAGE_CHANNELS, for a thread MANAGE_THREADS, and MANAGE_ROLES
        too for `permission_overwrites`. To open a thread again that is
        not locked, SEND_MESSAGES_IN_THREADS is enough.

        Args:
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
            rtc_region: Where the call runs.
                `RESTClient.list_voice_regions` has the IDs. With None,
                Discord chooses.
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
        return await self._client.modify_channel(
            self.id,
            name=name,
            type=type,
            parent_id=parent_id,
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
            archived=archived,
            locked=locked,
            invitable=invitable,
            auto_archive_duration=auto_archive_duration,
            applied_tags=unique.find_ids(applied_tags),
            reason=reason,
        )

    async def delete(
        self, *, reason: str | None = None
    ) -> channels_lib.Channel:
        """Deletes this channel or thread for good.

        Nobody can bring it back, and its messages are gone too. The
        channels in a category stay. A channel for direct messages is
        only closed.

        The bot needs the permission MANAGE_CHANNELS, or MANAGE_THREADS
        for a thread.

        Args:
            reason: The text for the server's audit log.
        """
        return await self._client.delete_channel(self.id, reason=reason)

    async def set_permissions(
        self,
        target: roles_lib.Role | users_lib.User | members_lib.Member | int,
        *,
        type: overwrites.PermissionOverwriteType | None = None,
        allow: inputs.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        deny: inputs.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Sets what a role or a person may do in this channel.

        It replaces the old exception for them, if there was one. The
        bot can only allow or forbid what it may do itself.

        The bot needs the permission MANAGE_ROLES.

        Args:
            target: The role or the person. If it is only an ID, say in
                `type` what it is.
            type: Whether the ID is a role or a person.
            allow: What they may do. Without it, nothing extra.
            deny: What they may not do. Without it, nothing is
                forbidden.
            reason: The text for the server's audit log.

        Raises:
            ValueError: `target` is an ID, and there is no `type`.
        """
        if isinstance(target, roles_lib.Role):
            type = overwrites.PermissionOverwriteType.ROLE
        elif not isinstance(target, int):
            type = overwrites.PermissionOverwriteType.MEMBER
        if type is None:
            raise ValueError(
                f"{target} can be a role or a person. Give the object, "
                "or type=models.PermissionOverwriteType.ROLE or MEMBER."
            )
        await self._client.edit_channel_permissions(
            self.id,
            _find_target(target),
            type=type,
            allow=allow,
            deny=deny,
            reason=reason,
        )

    async def remove_permissions(
        self,
        target: roles_lib.Role | users_lib.User | members_lib.Member | int,
        *,
        reason: str | None = None,
    ) -> None:
        """Removes the exception for a role or a person in this channel.

        The bot needs the permission MANAGE_ROLES.

        Args:
            target: The role or the person, or their ID.
            reason: The text for the server's audit log.
        """
        await self._client.delete_channel_permission(
            self.id, _find_target(target), reason=reason
        )

    async def create_invite(
        self,
        *,
        max_age: inputs.Maybe[int] = msgspec.UNSET,
        max_uses: inputs.Maybe[int] = msgspec.UNSET,
        temporary: inputs.Maybe[bool] = msgspec.UNSET,
        unique: inputs.Maybe[bool] = msgspec.UNSET,
        target_type: inputs.Maybe[invites.InviteTargetType] = msgspec.UNSET,
        target_user_id: inputs.Maybe[int] = msgspec.UNSET,
        target_application_id: inputs.Maybe[int] = msgspec.UNSET,
        target_user_ids: inputs.Maybe[Sequence[int]] = msgspec.UNSET,
        target_users_file: inputs.Maybe[drafts.Upload] = msgspec.UNSET,
        role_ids: inputs.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> invites.Invite:
        """Makes an invite to this channel.

        Discord may return an old invite with the same settings, unless
        you ask for a `unique` one.

        The bot needs the permission CREATE_INSTANT_INVITE.

        Args:
            max_age: How many seconds it works, up to 604,800. 0 is
                forever, and it is one day without this.
            max_uses: How many people can use it, up to 100. 0 means no
                limit.
            temporary: Whether people leave the server again when they
                go offline without a role.
            unique: Whether to make a new one in any case.
            target_type: What people see when they join a call with it.
            target_user_id: Whose stream to open, for `STREAM`.
            target_application_id: Which activity to open, for
                `EMBEDDED_APPLICATION`.
            target_user_ids: Only these people can use it, up to 1,000.
            target_users_file: The same for more people: a CSV file, as
                a `layouts.File`, with one ID on each line. Give only
                one of the two.
            role_ids: Roles that people get with it. The bot needs
                MANAGE_ROLES for that.
            reason: The text for the server's audit log.
        """
        return await self._client.create_channel_invite(
            self.id,
            max_age=max_age,
            max_uses=max_uses,
            temporary=temporary,
            unique=unique,
            target_type=target_type,
            target_user_id=target_user_id,
            target_application_id=target_application_id,
            target_user_ids=target_user_ids,
            target_users_file=target_users_file,
            role_ids=role_ids,
            reason=reason,
        )

    async def fetch_invites(self) -> list[invites.Invite]:
        """Returns all invites to this channel.

        The bot needs the permission MANAGE_CHANNELS.
        """
        return await self._client.get_channel_invites(self.id)

    async def create_webhook(
        self,
        *,
        name: str,
        avatar: inputs.Maybe[bytes | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> webhooks.Webhook:
        """Makes a webhook, which can post without the bot.

        Treat its `token` and `url` like a password.
        `restful.WebhookClient` posts with the URL.

        The bot needs the permission MANAGE_WEBHOOKS.

        Args:
            name: Up to 80 characters. The words `clyde` and `discord`
                are not allowed.
            avatar: The bytes of its picture.
            reason: The text for the server's audit log.
        """
        return await self._client.create_webhook(
            self.id, name=name, avatar=avatar, reason=reason
        )

    async def fetch_webhooks(self) -> list[webhooks.Webhook]:
        """Returns the webhooks of this channel.

        The bot needs the permission MANAGE_WEBHOOKS.
        """
        return await self._client.get_channel_webhooks(self.id)

    async def follow(
        self,
        destination: channels_lib.Channel | int,
        *,
        reason: str | None = None,
    ) -> channels_lib.FollowedChannel:
        """Sends the news of this channel to another channel too.

        The bot needs the permission MANAGE_WEBHOOKS in the channel that
        gets the news.

        Args:
            destination: The channel that gets the news, or its ID.
            reason: The text for the server's audit log.
        """
        return await self._client.follow_announcement_channel(
            self.id,
            webhook_channel_id=unique.find_id(destination),
            reason=reason,
        )

    async def set_voice_status(
        self, status: str | None, *, reason: str | None = None
    ) -> None:
        """Sets the line of text below this voice channel.

        While the bot is not in the call, it needs MANAGE_CHANNELS too.

        The bot needs the permission SET_VOICE_CHANNEL_STATUS.

        Args:
            status: Up to 500 characters. None removes the text.
            reason: The text for the server's audit log.
        """
        await self._client.set_voice_channel_status(
            self.id, status=status, reason=reason
        )

    async def play_sound(
        self,
        sound: sounds_lib.SoundboardSound | int,
        *,
        source_guild_id: inputs.Maybe[int] = msgspec.UNSET,
    ) -> None:
        """Plays a sound of the soundboard in this voice channel.

        The bot must be in the call, and nobody may have muted or
        deafened it. For a sound of another server it needs
        USE_EXTERNAL_SOUNDS too.

        The bot needs the permissions SPEAK and USE_SOUNDBOARD.

        Args:
            sound: The sound, or its ID.
            source_guild_id: The server of the sound, if it is another
                one. A `SoundboardSound` knows that itself.
        """
        if source_guild_id is msgspec.UNSET and not isinstance(sound, int):
            source_guild_id = connected.find_guild_id(sound) or msgspec.UNSET
        await self._client.send_soundboard_sound(
            self.id,
            sound_id=sound if isinstance(sound, int) else sound.sound_id,
            source_guild_id=source_guild_id,
        )

    async def create_stage_instance(
        self,
        topic: str,
        *,
        privacy_level: inputs.Maybe[
            stages.StageInstancePrivacyLevel
        ] = msgspec.UNSET,
        guild_scheduled_event_id: inputs.Maybe[int] = msgspec.UNSET,
        send_start_notification: inputs.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> stages.StageInstance:
        """Starts a talk in this stage channel.

        The bot must be a moderator of it. For that it needs the
        permissions MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.
        Without `send_start_notification`, nobody gets a ping.

        Args:
            topic: What people talk about, up to 120 characters.
            privacy_level: Who can see it. `GUILD_ONLY` without this.
            guild_scheduled_event_id: The planned event that starts with
                it.
            send_start_notification: Whether to ping `@everyone` in the
                server. The bot needs MENTION_EVERYONE for that.
            reason: The text for the server's audit log.
        """
        return await self._client.create_stage_instance(
            channel_id=self.id,
            topic=topic,
            privacy_level=privacy_level,
            guild_scheduled_event_id=guild_scheduled_event_id,
            send_start_notification=send_start_notification,
            reason=reason,
        )


def _find_target(
    target: roles_lib.Role | users_lib.User | members_lib.Member | int,
) -> int:
    """Returns the ID of whoever an exception in a channel is for."""
    if isinstance(target, roles_lib.Role):
        return target.id
    return member_actions.find_user_id(target)
