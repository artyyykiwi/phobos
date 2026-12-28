"""What a bot can do with a message."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
import contextlib
from typing import TYPE_CHECKING, Unpack

import msgspec

from phobos.models.basics import servers
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import typing_signs
from phobos.models.guilds import member_actions

if TYPE_CHECKING:
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import threads
    from phobos.models.expressions import emojis as emojis_lib
    from phobos.models.expressions import stickers as stickers_lib
    from phobos.models.guilds import members as members_lib
    from phobos.models.messages import messages as messages_lib
    from phobos.models.messages import polls
    from phobos.models.messages import reactions
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs
    from phobos.models.users import users as users_lib


class MessageActions(servers.GuildPartActions):
    """The methods of a message."""

    __slots__ = ()

    id: snowflakes.Snowflake
    channel_id: snowflakes.Snowflake

    async def respond(
        self,
        message: str | drafts.Draft = "",
        *,
        stickers: Sequence[stickers_lib.StickerItem | int] = (),
        tts: bool = False,
        **parts: Unpack[drafts.MessageParts],
    ) -> messages_lib.Message:
        """Sends a new message into the same channel.

        It is no reply, so it does not point to this message. The bot
        needs the permission SEND_MESSAGES, or in a thread
        SEND_MESSAGES_IN_THREADS.

        Args:
            message: Text, a `layouts.Embed` or a `layouts.Message`.
            stickers: Up to three stickers of the server, or their IDs.
                The text may be empty then. A layout cannot have any.
            tts: Whether Discord reads the text out loud to everyone who
                has the channel open. The bot needs the permission
                SEND_TTS_MESSAGES.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        return await self._client.send(
            self.channel_id,
            message,
            stickers=unique.find_ids(stickers),
            tts=tts,
            **parts,
        )

    async def reply(
        self,
        message: str | drafts.Draft = "",
        *,
        stickers: Sequence[stickers_lib.StickerItem | int] = (),
        tts: bool = False,
        **parts: Unpack[drafts.MessageParts],
    ) -> messages_lib.Message:
        """Replies to this message, without a ping for its author.

        If this message is gone, the new one arrives without it. The bot
        needs what `respond` needs, and READ_MESSAGE_HISTORY too.

        Args:
            message: Text, a `layouts.Embed` or a `layouts.Message`.
            stickers: See `respond`.
            tts: See `respond`.
            **parts: See `respond`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        return await self._client.send(
            self.channel_id,
            message,
            reply_to=self.id,
            stickers=unique.find_ids(stickers),
            tts=tts,
            **parts,
        )

    def typing(self) -> contextlib.AbstractAsyncContextManager[None]:
        """Shows that the bot is typing in the channel of this message.

        `Channel.typing` says more.

            async with event.typing():
                answer = await think(event.content)
            await event.reply(answer)
        """
        return typing_signs.show(self._client, self.channel_id)

    async def edit(
        self,
        message: str | drafts.Draft,
        **parts: Unpack[drafts.MessageParts],
    ) -> messages_lib.Message:
        """Changes this message, so that it looks like the new one.

        A bot can only do this with its own messages. Old embeds,
        buttons and files go away, unless the new message has them too.
        Discord cannot add a poll to an old message, and cannot turn a
        layout back into a classic one.

        Args:
            message: Text, a `layouts.Embed` or a `layouts.Message`.
            **parts: See `respond`. An edit cannot be `silent`, and it
                cannot bring a `poll`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
        """
        return await self._client.edit_message(
            self.channel_id, self.id, message, **parts
        )

    async def delete(self) -> None:
        """Deletes this message.

        The bot needs the permission MANAGE_MESSAGES if someone else
        wrote it.
        """
        await self._client.delete_message(self.channel_id, self.id)

    async def react(self, emoji: str | emojis_lib.PartialEmoji) -> None:
        """Adds a reaction of the bot.

        The bot needs the permission READ_MESSAGE_HISTORY, and
        ADD_REACTIONS if nobody has used this emoji here yet.

        Args:
            emoji: The emoji itself, such as one from `reactions`, or
                `<:name:id>` for one that a server made.
        """
        await self._client.react(self.channel_id, self.id, _write_emoji(emoji))

    async def remove_reaction(
        self,
        emoji: str | emojis_lib.PartialEmoji,
        user: users_lib.User | members_lib.Member | int | None = None,
    ) -> None:
        """Removes the reaction of the bot, or of another person.

        The bot needs the permission MANAGE_MESSAGES for other people.

        Args:
            emoji: The emoji itself, such as one from `reactions`, or
                `<:name:id>` for one that a server made.
            user: The person, or their ID. Without it, the bot itself.
        """
        place = (self.channel_id, self.id, _write_emoji(emoji))
        if user is None:
            await self._client.delete_own_reaction(*place)
        else:
            await self._client.delete_user_reaction(
                *place, member_actions.find_user_id(user)
            )

    async def clear_reactions(
        self, emoji: str | emojis_lib.PartialEmoji | None = None
    ) -> None:
        """Removes all reactions, or all with one emoji.

        The bot needs the permission MANAGE_MESSAGES.

        Args:
            emoji: The emoji itself, such as one from `reactions`, or
                `<:name:id>` for one that a server made. Without it, all
                emojis go.
        """
        place = (self.channel_id, self.id)
        if emoji is None:
            await self._client.delete_all_reactions(*place)
        else:
            await self._client.delete_all_reactions_for_emoji(
                *place, _write_emoji(emoji)
            )

    def fetch_reactions(
        self,
        emoji: str | emojis_lib.PartialEmoji,
        *,
        type: inputs.Maybe[reactions.ReactionType] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[users_lib.User]:
        """Reads everyone who reacted to this message with one emoji.

        Args:
            emoji: The emoji itself, such as one from `reactions`, or
                `<:name:id>` for one that a server made.
            type: Whether to list normal reactions or the paid ones.
            most: How many to read. Without it, all of them.
        """
        return self._client.reactions(
            self.channel_id, self.id, _write_emoji(emoji), type=type, most=most
        )

    async def pin(self, *, reason: str | None = None) -> None:
        """Pins this message to its channel.

        The bot needs the permission PIN_MESSAGES.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.pin_message(self.channel_id, self.id, reason=reason)

    async def unpin(self, *, reason: str | None = None) -> None:
        """Takes the pin off this message.

        The message itself stays.

        The bot needs the permission PIN_MESSAGES.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.unpin_message(
            self.channel_id, self.id, reason=reason
        )

    async def publish(self) -> messages_lib.Message:
        """Publishes this message to all channels that follow this one.

        It works only in a channel for announcements. The bot needs the
        permission SEND_MESSAGES, and MANAGE_MESSAGES too if someone
        else wrote the message.
        """
        return await self._client.crosspost_message(self.channel_id, self.id)

    async def start_thread(
        self,
        name: str,
        *,
        auto_archive_duration: inputs.Maybe[
            threads.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        rate_limit_per_user: inputs.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> channels_lib.Channel:
        """Starts a thread under this message.

        The bot needs the permission CREATE_PUBLIC_THREADS.

        Args:
            name: Up to 100 characters.
            auto_archive_duration: When it leaves the list, if nobody
                writes.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            reason: The text for the server's audit log.
        """
        return await self._client.start_thread(
            self.channel_id,
            self.id,
            name,
            auto_archive_duration=auto_archive_duration,
            rate_limit_per_user=rate_limit_per_user,
            reason=reason,
        )

    async def end_poll(self) -> messages_lib.Message:
        """Ends the poll in this message now.

        Nobody can vote any more. A bot can only end its own polls.
        """
        return await self._client.end_poll(self.channel_id, self.id)

    def fetch_voters(
        self, answer: polls.PollAnswer | int, *, most: int | None = None
    ) -> AsyncGenerator[users_lib.User]:
        """Reads everyone who chose one answer of the poll.

        Args:
            answer: The answer, or its `answer_id`.
            most: How many to read. Without it, all of them.
        """
        return self._client.answer_voters(
            self.channel_id,
            self.id,
            answer if isinstance(answer, int) else answer.answer_id,
            most=most,
        )

    async def fetch(self) -> messages_lib.Message:
        """Asks Discord for this message as it is now.

        The bot needs the permissions VIEW_CHANNEL and
        READ_MESSAGE_HISTORY.
        """
        return await self._client.get_channel_message(self.channel_id, self.id)

    async def fetch_channel(self) -> channels_lib.Channel:
        """Returns the channel or the thread of this message."""
        return await self._client.get_channel(self.channel_id)


def _write_emoji(emoji: str | emojis_lib.PartialEmoji) -> str:
    """Writes an emoji the way Discord wants it in a URL."""
    if isinstance(emoji, str):
        return emoji
    if emoji.id is not None:
        return f"{emoji.name or '_'}:{int(emoji.id)}"
    if not emoji.name:
        raise ValueError("This emoji has no name and no ID.")
    return emoji.name
