"""What a bot can do with threads, and where they start."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from typing import TYPE_CHECKING, Unpack

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import member_actions

if TYPE_CHECKING:
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import threads
    from phobos.models.expressions import stickers as stickers_lib
    from phobos.models.guilds import members as members_lib
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs
    from phobos.models.users import users as users_lib


class ThreadActions(connected.Connected):
    """The methods of a channel about threads."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def start_thread(
        self,
        name: str,
        *,
        type: inputs.Maybe[channels_lib.ChannelType] = msgspec.UNSET,
        auto_archive_duration: inputs.Maybe[
            threads.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        invitable: inputs.Maybe[bool] = msgspec.UNSET,
        rate_limit_per_user: inputs.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> channels_lib.Channel:
        """Starts a thread that belongs to no message.

        `Message.start_thread` starts one under a message, and
        `create_post` is for a forum. The bot needs the permission
        CREATE_PUBLIC_THREADS or CREATE_PRIVATE_THREADS.

        Args:
            name: Up to 100 characters.
            type: Which kind of thread. Without it, a private one.
            auto_archive_duration: How long it stays in the list when
                nobody writes.
            invitable: Whether everyone in a private thread can add
                people.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            reason: The text for the server's audit log.
        """
        return await self._client.start_thread_without_message(
            self.id,
            name=name,
            type=type,
            auto_archive_duration=auto_archive_duration,
            invitable=invitable,
            rate_limit_per_user=rate_limit_per_user,
            reason=reason,
        )

    async def create_post(
        self,
        name: str,
        message: str | drafts.Draft = "",
        *,
        stickers: Sequence[stickers_lib.StickerItem | int] = (),
        applied_tags: inputs.Maybe[
            Sequence[channels_lib.ForumTag | int]
        ] = msgspec.UNSET,
        auto_archive_duration: inputs.Maybe[
            threads.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        rate_limit_per_user: inputs.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
        **parts: Unpack[drafts.MessageParts],
    ) -> channels_lib.Channel:
        """Makes a post in this forum: a thread with its first message.

        The bot needs the permission SEND_MESSAGES.

        Args:
            name: The title, up to 100 characters.
            message: The first message: text, a `layouts.Embed` or a
                `layouts.Message`.
            stickers: Up to three stickers of the server, or their IDs.
                The text may be empty then.
            applied_tags: Up to five labels, or their IDs. Some forums
                want at least one.
            auto_archive_duration: When it leaves the list, if nobody
                writes.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            reason: The text for the server's audit log.
            **parts: What else belongs to the message, such as `embeds`,
                `files` and `components`. See `models.MessageParts`.

        Raises:
            errors.InvalidMessageError: Discord would refuse the
                message, so nothing was sent.
        """
        return await self._client.start_forum_thread(
            self.id,
            name,
            message,
            stickers=unique.find_ids(stickers),
            applied_tags=unique.find_ids(applied_tags),
            auto_archive_duration=auto_archive_duration,
            rate_limit_per_user=rate_limit_per_user,
            reason=reason,
            **parts,
        )

    def fetch_archived_threads(
        self, *, private: bool = False, most: int | None = None
    ) -> AsyncGenerator[channels_lib.Channel]:
        """Reads the old threads of this channel, which are put away.

        The last one that this happened to comes first.

        The bot needs the permission READ_MESSAGE_HISTORY, and for the
        private ones MANAGE_THREADS too.

        Args:
            private: Whether to read the private threads instead of
                those that everyone can see.
            most: How many to read. Without it, all of them.
        """
        if private:
            return self._client.private_archived_threads(self.id, most=most)
        return self._client.public_archived_threads(self.id, most=most)

    async def join(self) -> None:
        """Puts the bot into this thread.

        This works only while the thread is not put away.
        """
        await self._client.join_thread(self.id)

    async def leave(self) -> None:
        """Takes the bot out of this thread.

        This works only while the thread is not put away.
        """
        await self._client.leave_thread(self.id)

    async def add_member(
        self, user: users_lib.User | members_lib.Member | int
    ) -> None:
        """Puts someone into this thread.

        The bot must be able to write there, and the thread must not be
        put away. Nothing happens if the person is in it already.

        Args:
            user: The person, or their ID.
        """
        await self._client.add_thread_member(
            self.id, member_actions.find_user_id(user)
        )

    async def remove_member(
        self, user: users_lib.User | members_lib.Member | int
    ) -> None:
        """Takes someone out of this thread.

        The bot needs the permission MANAGE_THREADS, except in a private
        thread that it started itself. The thread must not be put away.

        Args:
            user: The person, or their ID.
        """
        await self._client.remove_thread_member(
            self.id, member_actions.find_user_id(user)
        )

    async def fetch_members(
        self,
        *,
        with_member: inputs.Maybe[bool] = msgspec.UNSET,
        after: inputs.Maybe[int] = msgspec.UNSET,
        limit: inputs.Maybe[int] = msgspec.UNSET,
    ) -> list[threads.ThreadMember]:
        """Returns who is in this thread.

        The app needs the Server Members Intent for this.

        Args:
            with_member: Whether to tell who they are in the server too.
                Then this returns up to 100 people, and `after` leads to
                the next ones. Such a `member` cannot act, until
                `models.connect` tells it the server.
            after: Only people with a larger ID than this one.
            limit: How many, up to 100.
        """
        return await self._client.list_thread_members(
            self.id, with_member=with_member, after=after, limit=limit
        )
