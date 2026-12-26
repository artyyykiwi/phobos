"""The calls about messages, reactions, pins and polls."""

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import Literal

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import replies
from phobos.restful import values


class MessageMethods(base.Caller):
    """The calls about messages, reactions, pins and polls."""

    async def get_channel_message(
        self, channel_id: int, message_id: int
    ) -> models.Message:
        """Returns one message.

        Without the Message Content Intent, the text of other people is
        empty. In the chat of a call, the bot needs CONNECT too.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.
        """
        return models.decode(
            await self.request(
                "GET", f"/channels/{channel_id:d}/messages/{message_id:d}"
            ),
            models.Message,
        )

    async def search_guild_messages(
        self,
        guild_id: int,
        *,
        content: values.Maybe[str] = msgspec.UNSET,
        slop: values.Maybe[int] = msgspec.UNSET,
        channel_id: values.Maybe[Sequence[int]] = msgspec.UNSET,
        author_id: values.Maybe[Sequence[int]] = msgspec.UNSET,
        author_type: values.Maybe[Sequence[str]] = msgspec.UNSET,
        mentions: values.Maybe[Sequence[int]] = msgspec.UNSET,
        mentions_role_id: values.Maybe[Sequence[int]] = msgspec.UNSET,
        mention_everyone: values.Maybe[bool] = msgspec.UNSET,
        replied_to_user_id: values.Maybe[Sequence[int]] = msgspec.UNSET,
        replied_to_message_id: values.Maybe[Sequence[int]] = msgspec.UNSET,
        pinned: values.Maybe[bool] = msgspec.UNSET,
        has: values.Maybe[Sequence[str]] = msgspec.UNSET,
        embed_type: values.Maybe[
            Sequence[models.SearchEmbedType]
        ] = msgspec.UNSET,
        embed_provider: values.Maybe[Sequence[str]] = msgspec.UNSET,
        link_hostname: values.Maybe[Sequence[str]] = msgspec.UNSET,
        attachment_filename: values.Maybe[Sequence[str]] = msgspec.UNSET,
        attachment_extension: values.Maybe[Sequence[str]] = msgspec.UNSET,
        include_nsfw: values.Maybe[bool] = msgspec.UNSET,
        min_id: values.Maybe[int] = msgspec.UNSET,
        max_id: values.Maybe[int] = msgspec.UNSET,
        sort_by: values.Maybe[models.SearchSortMode] = msgspec.UNSET,
        sort_order: values.Maybe[Literal["asc", "desc"]] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
        offset: values.Maybe[int] = msgspec.UNSET,
    ) -> models.MessageSearchResults | models.SearchIndexNotReady:
        """Searches for messages in a whole server.

        The bot needs the Message Content Intent. If Discord must read
        the server first, the answer is `models.SearchIndexNotReady`.
        Then try again after its `retry_after`. A page can have fewer
        messages than you asked for, also when there are more.

        The bot needs the permission READ_MESSAGE_HISTORY.

        Args:
            guild_id: The server.
            content: Words from the text, up to 1,024 characters.
            slop: How many other words can stand between the words of
                `content`, up to 100. It is 2 without this.
            channel_id: Only messages in these channels, up to 500.
            author_id: Only messages of these people, up to 100.
            author_type: A list of `models.SearchAuthorType`. With a
                minus in front, it finds all others.
            mentions: Only messages that mention one of these people, up
                to 100.
            mentions_role_id: Only messages that mention one of these
                roles, up to 100.
            mention_everyone: Only messages with `@everyone`, or only
                the others.
            replied_to_user_id: Only replies to these people, up to 100.
            replied_to_message_id: Only replies to these messages, up to
                100.
            pinned: Only pinned messages, or only the others.
            has: A list of `models.SearchHasType`, such as pictures and
                links. With a minus in front, it finds all others.
            embed_type: Only messages with such an embed.
            embed_provider: Only embeds from these sites, such as
                `Tenor`. Capital letters matter.
            link_hostname: Only links to these sites, such as
                `example.com`.
            attachment_filename: Only files with these names.
            attachment_extension: Only files of these kinds, such as
                `txt`.
            include_nsfw: Whether to search channels for adults too. It
                is False without this.
            min_id: Only messages that are newer than this ID.
            max_id: Only messages that are older than this ID.
            sort_by: What comes first: the best match, or by time.
            sort_order: `asc` for the oldest first, or `desc`. Only for
                a list by time.
            limit: How many, up to 25.
            offset: How many to skip, up to 9,975. For more, use
                `max_id`.
        """
        return replies.read_search(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/messages/search",
                query=values.given(
                    content=content,
                    slop=slop,
                    channel_id=channel_id,
                    author_id=author_id,
                    author_type=author_type,
                    mentions=mentions,
                    mentions_role_id=mentions_role_id,
                    mention_everyone=mention_everyone,
                    replied_to_user_id=replied_to_user_id,
                    replied_to_message_id=replied_to_message_id,
                    pinned=pinned,
                    has=has,
                    embed_type=embed_type,
                    embed_provider=embed_provider,
                    link_hostname=link_hostname,
                    attachment_filename=attachment_filename,
                    attachment_extension=attachment_extension,
                    include_nsfw=include_nsfw,
                    min_id=min_id,
                    max_id=max_id,
                    sort_by=sort_by,
                    sort_order=sort_order,
                    limit=limit,
                    offset=offset,
                ),
            ),
            models.MessageSearchResults,
        )

    async def crosspost_message(
        self, channel_id: int, message_id: int
    ) -> models.Message:
        """Publishes a message to all channels that follow this one.

        It works only in a channel for announcements. The bot needs the
        permission SEND_MESSAGES, and MANAGE_MESSAGES too if someone
        else wrote the message.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/channels/{channel_id:d}/messages/{message_id:d}/crosspost",
            ),
            models.Message,
        )

    async def bulk_delete_messages(
        self,
        channel_id: int,
        *,
        messages: Sequence[int],
        reason: str | None = None,
    ) -> None:
        """Deletes many messages of a server at once, for good.

        They must be younger than two weeks. If one is older or comes
        twice, Discord deletes nothing.

        The bot needs the permission MANAGE_MESSAGES.

        Args:
            channel_id: The channel.
            messages: The IDs of the messages, from 2 to 100.
            reason: The text for the server's audit log.
        """
        await self.request(
            "POST",
            f"/channels/{channel_id:d}/messages/bulk-delete",
            json=values.given(messages=values.snowflakes(messages)),
            reason=reason,
        )

    async def get_channel_pins(
        self,
        channel_id: int,
        *,
        before: values.Maybe[datetime.datetime] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.ChannelPins:
        """Returns what is pinned to a channel, the newest pin first.

        Without the permission READ_MESSAGE_HISTORY, the list is empty.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            before: Only what was pinned before this moment.
            limit: How many, up to 50.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/messages/pins",
                query=values.given(before=before, limit=limit),
            ),
            models.ChannelPins,
        )

    def channel_pins(
        self, channel_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.MessagePin]:
        """Reads everything that is pinned to a channel.

        The newest pin comes first. Without the permission
        READ_MESSAGE_HISTORY, there is nothing.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.

        Args:
            channel_id: The channel.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda before, limit: self.get_channel_pins(
                channel_id, before=before, limit=limit
            ),
            lambda page: page.items,
            lambda pin: pin.pinned_at,
            size=50,
            most=most,
            has_more=lambda page: page.has_more,
        )

    async def pin_message(
        self, channel_id: int, message_id: int, *, reason: str | None = None
    ) -> None:
        """Pins a message to its channel.

        The bot needs the permission PIN_MESSAGES.
        """
        await self.request(
            "PUT",
            f"/channels/{channel_id:d}/messages/pins/{message_id:d}",
            reason=reason,
        )

    async def unpin_message(
        self, channel_id: int, message_id: int, *, reason: str | None = None
    ) -> None:
        """Takes the pin off a message.

        The message itself stays.

        The bot needs the permission PIN_MESSAGES.
        """
        await self.request(
            "DELETE",
            f"/channels/{channel_id:d}/messages/pins/{message_id:d}",
            reason=reason,
        )

    async def get_reactions(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        *,
        type: values.Maybe[models.ReactionType] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.User]:
        """Returns who reacted to a message with one emoji.

        Args:
            channel_id: The channel.
            message_id: The message.
            emoji: The emoji itself, or `name:id` for one that a server
                made.
            type: Whether to list normal reactions or the paid ones.
            after: Only people with a larger ID than this one.
            limit: How many, up to 100. It is 25 without this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/messages/{message_id:d}"
                f"/reactions/{values.part(emoji)}",
                query=values.given(type=type, after=after, limit=limit),
            ),
            list[models.User],
        )

    def reactions(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        *,
        type: values.Maybe[models.ReactionType] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[models.User]:
        """Reads everyone who reacted to a message with one emoji.

        Args:
            channel_id: The channel.
            message_id: The message.
            emoji: The emoji itself, or `name:id` for one that a server
                made.
            type: Whether to list normal reactions or the paid ones.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.get_reactions(
                channel_id,
                message_id,
                emoji,
                type=type,
                after=after,
                limit=limit,
            ),
            lambda page: page,
            lambda user: user.id,
            size=100,
            most=most,
            start=0,
        )

    async def delete_own_reaction(
        self, channel_id: int, message_id: int, emoji: str
    ) -> None:
        """Takes back a reaction of the bot."""
        await self.request(
            "DELETE",
            f"/channels/{channel_id:d}/messages/{message_id:d}"
            f"/reactions/{values.part(emoji)}/@me",
        )

    async def delete_user_reaction(
        self, channel_id: int, message_id: int, emoji: str, user_id: int
    ) -> None:
        """Removes the reaction of one person.

        The bot needs the permission MANAGE_MESSAGES.
        """
        await self.request(
            "DELETE",
            f"/channels/{channel_id:d}/messages/{message_id:d}"
            f"/reactions/{values.part(emoji)}/{user_id:d}",
        )

    async def delete_all_reactions_for_emoji(
        self, channel_id: int, message_id: int, emoji: str
    ) -> None:
        """Removes one emoji from a message, whoever chose it.

        The bot needs the permission MANAGE_MESSAGES.
        """
        await self.request(
            "DELETE",
            f"/channels/{channel_id:d}/messages/{message_id:d}"
            f"/reactions/{values.part(emoji)}",
        )

    async def delete_all_reactions(
        self, channel_id: int, message_id: int
    ) -> None:
        """Removes every reaction from a message.

        The bot needs the permission MANAGE_MESSAGES.
        """
        await self.request(
            "DELETE",
            f"/channels/{channel_id:d}/messages/{message_id:d}/reactions",
        )

    async def get_answer_voters(
        self,
        channel_id: int,
        message_id: int,
        answer_id: int,
        *,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.PollAnswerVoters:
        """Returns who chose one answer of a poll.

        Args:
            channel_id: The channel.
            message_id: The message.
            answer_id: The number of the answer, from the poll.
            after: Only people with a larger ID than this one.
            limit: How many, up to 100. It is 25 without this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/channels/{channel_id:d}/polls/{message_id:d}"
                f"/answers/{answer_id:d}",
                query=values.given(after=after, limit=limit),
            ),
            models.PollAnswerVoters,
        )

    def answer_voters(
        self,
        channel_id: int,
        message_id: int,
        answer_id: int,
        *,
        most: int | None = None,
    ) -> AsyncGenerator[models.User]:
        """Reads everyone who chose one answer of a poll.

        Args:
            channel_id: The channel.
            message_id: The message.
            answer_id: The number of the answer, from the poll.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.get_answer_voters(
                channel_id, message_id, answer_id, after=after, limit=limit
            ),
            lambda page: page.users,
            lambda user: user.id,
            size=100,
            most=most,
            start=0,
        )

    async def end_poll(
        self, channel_id: int, message_id: int
    ) -> models.Message:
        """Ends a poll of the bot now.

        Nobody can vote any more. Polls of other people cannot be ended.
        """
        return models.decode(
            await self.request(
                "POST", f"/channels/{channel_id:d}/polls/{message_id:d}/expire"
            ),
            models.Message,
        )
