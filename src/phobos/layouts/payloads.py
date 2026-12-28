"""How a message looks as Discord's JSON.

People build a `Message`. These classes turn it into Discord's own
fields and shapes.
"""

from collections.abc import Iterable, Sequence
import datetime
from typing import Final, Self

import msgspec

from phobos import models
from phobos.layouts import embeds as embeds_lib
from phobos.layouts import messages

LAYOUT_FLAG: Final = 1 << 15
"""Tells Discord that a message is a layout."""

PRIVATE_FLAG: Final = 1 << 6
"""Only the person who used the command or the button sees it."""

type Maybe[T] = T | msgspec.UnsetType
"""A field that is left out while it is `UNSET`."""


class MentionsPayload(msgspec.Struct, frozen=True, kw_only=True):
    """Whom Discord may ping."""

    parse: tuple[str, ...]
    """What Discord looks for in the text."""

    users: Maybe[tuple[models.Snowflake, ...]] = msgspec.UNSET
    roles: Maybe[tuple[models.Snowflake, ...]] = msgspec.UNSET

    @classmethod
    def build(cls, mentions: messages.Mentions) -> Self:
        """Names what is allowed. Discord stops all other pings."""
        users = mentions.users
        wanted = {"users": users is True, "everyone": mentions.everyone}
        return cls(
            parse=tuple(kind for kind, allowed in wanted.items() if allowed),
            users=_list_ids(() if isinstance(users, bool) else users),
            roles=_list_ids(mentions.roles),
        )


class EmbedPayload(
    msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True
):
    """An embed, with its pictures as objects."""

    title: str | None = None
    description: str | None = None
    url: str | None = None
    color: int | None = None
    timestamp: datetime.datetime | None = None
    author: embeds_lib.Author | None = None
    footer: embeds_lib.Footer | None = None
    image: models.Media | None = None
    thumbnail: models.Media | None = None
    fields: tuple[embeds_lib.Field, ...] = ()

    @classmethod
    def build(cls, embed: embeds_lib.Embed) -> Self:
        """Wraps the pictures and keeps the rest."""
        return cls(
            title=embed.title,
            description=embed.description,
            url=embed.url,
            color=embed.color,
            timestamp=embed.timestamp,
            author=embeds_lib.find_author(embed),
            footer=embeds_lib.find_footer(embed),
            image=models.Media(url=embed.image) if embed.image else None,
            thumbnail=(
                models.Media(url=embed.thumbnail) if embed.thumbnail else None
            ),
            fields=tuple(embed.fields),
        )


class PollText(msgspec.Struct, frozen=True, kw_only=True):
    """The text of a question or an answer."""

    text: str


class PollAnswer(msgspec.Struct, frozen=True, kw_only=True):
    """One answer to pick."""

    poll_media: PollText


class PollPayload(msgspec.Struct, frozen=True, kw_only=True):
    """A new poll."""

    question: PollText
    answers: tuple[PollAnswer, ...]
    duration: int
    allow_multiselect: bool

    @classmethod
    def build(cls, poll: messages.Poll) -> Self:
        """Wraps every text."""
        return cls(
            question=PollText(text=poll.question),
            answers=tuple(
                PollAnswer(poll_media=PollText(text=answer))
                for answer in poll.answers
            ),
            duration=poll.hours,
            allow_multiselect=poll.multiple,
        )


class AttachmentPayload(
    msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True
):
    """What Discord must know about a file beside its data."""

    id: int
    """The place of the file in the upload."""

    filename: str
    description: str | None = None
    is_spoiler: bool = False


class ReferencePayload(msgspec.Struct, frozen=True, kw_only=True):
    """The message that a new one replies to."""

    message_id: models.Snowflake
    fail_if_not_exists: bool = False
    """Whether Discord refuses a reply to a message that is gone."""


class MessagePayload(msgspec.Struct, frozen=True, kw_only=True):
    """A message for any call that sends or changes one."""

    allowed_mentions: MentionsPayload
    """Always there. Without it, Discord pings everyone it can."""

    content: Maybe[str | None] = msgspec.UNSET
    embeds: Maybe[tuple[EmbedPayload, ...]] = msgspec.UNSET
    components: Maybe[tuple[models.Component, ...]] = msgspec.UNSET
    attachments: Maybe[tuple[AttachmentPayload, ...]] = msgspec.UNSET
    poll: Maybe[PollPayload] = msgspec.UNSET
    flags: Maybe[int] = msgspec.UNSET

    message_reference: Maybe[ReferencePayload] = msgspec.UNSET
    """Makes it a reply. Only for messages in a channel."""

    sticker_ids: Maybe[tuple[models.Snowflake, ...]] = msgspec.UNSET
    """The stickers. Webhooks cannot send any."""

    tts: Maybe[bool] = msgspec.UNSET
    """Whether Discord reads the text out loud."""

    username: Maybe[str] = msgspec.UNSET
    """The name to show. Only for webhooks."""

    avatar_url: Maybe[str] = msgspec.UNSET
    """The address of the picture beside it. Only for webhooks."""

    thread_name: Maybe[str] = msgspec.UNSET
    """The title of a new post in a forum. Only for webhooks."""

    applied_tags: Maybe[tuple[models.Snowflake, ...]] = msgspec.UNSET
    """The labels of that post."""

    nonce: Maybe[str] = msgspec.UNSET
    """Marks one message. Only for messages in a channel."""

    enforce_nonce: Maybe[bool] = msgspec.UNSET
    """Whether Discord drops a message with a nonce that it knows."""

    @classmethod
    def edit(cls, message: messages.Message) -> Self:
        """Describes the whole message, also what is empty.

        Discord keeps what an edit does not name. This names it all, so
        the message then looks exactly like the new one.
        """
        return cls(
            allowed_mentions=MentionsPayload.build(message.mentions),
            content=message.content or None,
            embeds=tuple(EmbedPayload.build(one) for one in message.embeds),
            components=(*message.components, *message.layout),
            attachments=tuple(
                AttachmentPayload(
                    id=number,
                    filename=file.name,
                    description=file.description,
                    is_spoiler=file.spoiler,
                )
                for number, file in enumerate(message.files)
            ),
            poll=(
                PollPayload.build(message.poll)
                if message.poll
                else msgspec.UNSET
            ),
            # 0 takes back an old `previews=False`. That one would hide
            # the embeds too, and nobody would hear of it.
            flags=(
                _find_flags(message)
                or (
                    msgspec.UNSET
                    if message.previews is None and not message.embeds
                    else 0
                )
            ),
        )

    @classmethod
    def new(
        cls,
        message: messages.Message,
        *,
        private: bool = False,
        reply_to: int | None = None,
        stickers: Sequence[int] = (),
        tts: bool = False,
    ) -> Self:
        """Describes a new message, without what is empty.

        Args:
            message: The message.
            private: Whether only one person sees it. Only answers to
                interactions can be private.
            reply_to: The ID of the message that it answers.
            stickers: The IDs of its stickers.
            tts: Whether Discord reads the text out loud.
        """
        whole = cls.edit(message)
        flags = _find_flags(message) | (PRIVATE_FLAG if private else 0)
        if message.silent:
            flags |= models.MessageFlags.SUPPRESS_NOTIFICATIONS
        return msgspec.structs.replace(
            whole,
            content=whole.content or msgspec.UNSET,
            embeds=whole.embeds or msgspec.UNSET,
            components=whole.components or msgspec.UNSET,
            attachments=whole.attachments or msgspec.UNSET,
            flags=int(flags) or msgspec.UNSET,
            message_reference=(
                msgspec.UNSET
                if reply_to is None
                else ReferencePayload(message_id=models.Snowflake(reply_to))
            ),
            sticker_ids=(
                tuple(map(models.Snowflake, stickers)) or msgspec.UNSET
            ),
            tts=tts or msgspec.UNSET,
        )


def _find_flags(message: messages.Message) -> int:
    """Returns the flags that a new message and an edit can have."""
    hidden = int(models.MessageFlags.SUPPRESS_EMBEDS)
    return (LAYOUT_FLAG if message.layout else 0) | (
        hidden if message.previews is False else 0
    )


def _list_ids(ids: Iterable[int]) -> Maybe[tuple[models.Snowflake, ...]]:
    """Names each ID only once, as Discord wants it."""
    return tuple(map(models.Snowflake, dict.fromkeys(ids))) or msgspec.UNSET
