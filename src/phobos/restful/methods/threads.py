"""The calls about threads, and the posts in forums."""

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import Literal

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import replies
from phobos.restful import values


class ThreadMethods(base.Caller):
    """The calls about threads, and the posts in forums."""

    async def start_thread_without_message(
        self,
        channel_id: int,
        *,
        name: str,
        type: values.Maybe[models.ChannelType] = msgspec.UNSET,
        auto_archive_duration: values.Maybe[
            models.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        invitable: values.Maybe[bool] = msgspec.UNSET,
        rate_limit_per_user: values.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Channel:
        """Starts a thread that belongs to no message.

        `start_thread` starts one under a message, and
        `start_forum_thread` makes a post in a forum. The bot needs the
        permission CREATE_PUBLIC_THREADS or CREATE_PRIVATE_THREADS.

        Args:
            channel_id: The channel.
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
        return models.decode(
            await self.request(
                "POST",
                f"/channels/{channel_id:d}/threads",
                json=values.given(
                    name=name,
                    type=type,
                    auto_archive_duration=auto_archive_duration,
                    invitable=invitable,
                    rate_limit_per_user=rate_limit_per_user,
                ),
                reason=reason,
            ),
            models.Channel,
        )

    async def search_threads(
        self,
        channel_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        slop: values.Maybe[int] = msgspec.UNSET,
        tag: values.Maybe[Sequence[int]] = msgspec.UNSET,
        archived: values.Maybe[bool] = msgspec.UNSET,
        min_id: values.Maybe[int] = msgspec.UNSET,
        max_id: values.Maybe[int] = msgspec.UNSET,
        sort_by: values.Maybe[
            Literal[
                "relevance",
                "creation_time",
                "last_message_time",
                "archive_time",
            ]
        ] = msgspec.UNSET,
        sort_order: values.Maybe[Literal["asc", "desc"]] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
        offset: values.Maybe[int] = msgspec.UNSET,
    ) -> models.ThreadSearch | models.SearchIndexNotReady:
        """Searches for threads in a channel or a forum.

        Discord does not explain this call in its documentation yet. If
        it must read the server first, the answer is
        `models.SearchIndexNotReady`. Then try again later.

        Args:
            channel_id: The channel.
            name: Words from the name of the thread.
            slop: How many other words can stand between the words of
                the name, up to 100.
            tag: The IDs of labels in a forum.
            archived: Only threads that are put away, or only the
                others.
            min_id: Only threads that are newer than this ID.
            max_id: Only threads that are older than this ID.
            sort_by: What comes first: the best match, or by one of the
                times.
            sort_order: `asc` for the oldest first, or `desc`. Only for
                a list by time.
            limit: How many, up to 25.
            offset: How many to skip, up to 9,975.
        """
        return replies.read_search(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/threads/search",
                query=values.given(
                    name=name,
                    slop=slop,
                    tag=values.commas(tag),
                    archived=archived,
                    min_id=min_id,
                    max_id=max_id,
                    sort_by=sort_by,
                    sort_order=sort_order,
                    limit=limit,
                    offset=offset,
                ),
            ),
            models.ThreadSearch,
        )

    async def list_active_guild_threads(
        self, guild_id: int
    ) -> models.ThreadList:
        """Returns every thread of a server that is not put away.

        The newest comes first, and private threads are there too.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/threads/active"),
            models.ThreadList,
        )

    async def list_public_archived_threads(
        self,
        channel_id: int,
        *,
        before: values.Maybe[datetime.datetime] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.ThreadList:
        """Returns old threads that everyone in a channel can see.

        They are put away. The last one that this happened to comes
        first.

        The bot needs the permission READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            before: Only threads that were put away before this moment.
            limit: How many, from 2 to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/threads/archived/public",
                query=values.given(before=before, limit=limit),
            ),
            models.ThreadList,
        )

    def public_archived_threads(
        self, channel_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Channel]:
        """Reads all old threads that everyone in a channel can see.

        They are put away. The last one that this happened to comes
        first.

        The bot needs the permission READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda before, limit: self.list_public_archived_threads(
                channel_id, before=before, limit=limit
            ),
            lambda page: page.threads,
            pages.when_archived,
            size=100,
            most=most,
            least=2,
            has_more=lambda page: page.has_more,
        )

    async def list_private_archived_threads(
        self,
        channel_id: int,
        *,
        before: values.Maybe[datetime.datetime] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.ThreadList:
        """Returns old private threads, also those without the bot.

        They are put away. The last one that this happened to comes
        first.

        The bot needs the permissions READ_MESSAGE_HISTORY and
        MANAGE_THREADS.

        Args:
            channel_id: The channel.
            before: Only threads that were put away before this moment.
            limit: How many, from 2 to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/threads/archived/private",
                query=values.given(before=before, limit=limit),
            ),
            models.ThreadList,
        )

    def private_archived_threads(
        self, channel_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Channel]:
        """Reads all old private threads, also those without the bot.

        They are put away. The last one that this happened to comes
        first.

        The bot needs the permissions READ_MESSAGE_HISTORY and
        MANAGE_THREADS.

        Args:
            channel_id: The channel.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda before, limit: self.list_private_archived_threads(
                channel_id, before=before, limit=limit
            ),
            lambda page: page.threads,
            pages.when_archived,
            size=100,
            most=most,
            least=2,
            has_more=lambda page: page.has_more,
        )

    async def list_joined_private_archived_threads(
        self,
        channel_id: int,
        *,
        before: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.ThreadList:
        """Returns old private threads that the bot is in.

        They are put away. The newest thread comes first.

        The bot needs the permission READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            before: Only threads that are older than this ID.
            limit: How many, from 2 to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/users/@me/threads/archived/private",
                query=values.given(before=before, limit=limit),
            ),
            models.ThreadList,
        )

    def joined_private_archived_threads(
        self, channel_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Channel]:
        """Reads all old private threads that the bot is in.

        They are put away. The newest thread comes first.

        The bot needs the permission READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda before, limit: self.list_joined_private_archived_threads(
                channel_id, before=before, limit=limit
            ),
            lambda page: page.threads,
            lambda thread: thread.id,
            size=100,
            most=most,
            least=2,
            has_more=lambda page: page.has_more,
        )

    async def join_thread(self, channel_id: int) -> None:
        """Puts the bot into a thread.

        This works only while the thread is not put away.
        """
        await self.request(
            "PUT", f"/channels/{channel_id:d}/thread-members/@me"
        )

    async def leave_thread(self, channel_id: int) -> None:
        """Takes the bot out of a thread.

        This works only while the thread is not put away.
        """
        await self.request(
            "DELETE", f"/channels/{channel_id:d}/thread-members/@me"
        )

    async def add_thread_member(self, channel_id: int, user_id: int) -> None:
        """Puts someone into a thread.

        The bot must be able to write there, and the thread must not be
        put away. Nothing happens if the person is in it already.
        """
        await self.request(
            "PUT", f"/channels/{channel_id:d}/thread-members/{user_id:d}"
        )

    async def remove_thread_member(
        self, channel_id: int, user_id: int
    ) -> None:
        """Takes someone out of a thread.

        The bot needs the permission MANAGE_THREADS, except in a private
        thread that it started itself. The thread must not be put away.
        """
        await self.request(
            "DELETE", f"/channels/{channel_id:d}/thread-members/{user_id:d}"
        )

    async def get_thread_member(
        self,
        channel_id: int,
        user_id: int,
        *,
        with_member: values.Maybe[bool] = msgspec.UNSET,
    ) -> models.ThreadMember:
        """Returns someone in a thread.

        If the person is not in it, this raises `errors.NotFoundError`.

        Args:
            channel_id: The thread.
            user_id: The person.
            with_member: Whether to tell who this is in the server too.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/thread-members/{user_id:d}",
                query=values.given(with_member=with_member),
            ),
            models.ThreadMember,
        )

    async def list_thread_members(
        self,
        channel_id: int,
        *,
        with_member: values.Maybe[bool] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.ThreadMember]:
        """Returns who is in a thread.

        The app needs the Server Members Intent for this.

        Args:
            channel_id: The thread.
            with_member: Whether to tell who they are in the server too.
                Then this returns up to 100 people, and `after` leads to
                the next ones.
            after: Only people with a larger ID than this one.
            limit: How many, up to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/thread-members",
                query=values.given(
                    with_member=with_member, after=after, limit=limit
                ),
            ),
            list[models.ThreadMember],
        )
