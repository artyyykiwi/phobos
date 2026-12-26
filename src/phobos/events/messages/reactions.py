"""Emojis that people put under a message, or take away."""

from phobos import models
from phobos.events import base


class ReactionEvent(base.Event):
    """The reactions under one message changed.

    These events need the intent `GUILD_MESSAGE_REACTIONS`, or
    `DIRECT_MESSAGE_REACTIONS` for direct messages.
    """

    __slots__ = ()

    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None


class MessageReactionAdd(
    models.Model, ReactionEvent, frozen=True, kw_only=True
):
    """Someone reacted to a message.

    The bot's own reactions come too. Compare `user_id` to skip them.
    """

    user_id: models.Snowflake
    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    member: models.Member | None = None
    """The same person. None in a direct message."""

    message_author_id: models.Snowflake | None = None
    """Who wrote the message, if Discord says so."""

    emoji: models.PartialEmoji = models.PartialEmoji()
    type: models.ReactionType = models.ReactionType.NORMAL
    burst: bool = False
    """Whether it is a super reaction, like the type `BURST`."""

    burst_colors: tuple[str, ...] = ()
    """The colors of the super reaction, such as `#5865f2`."""


class MessageReactionRemove(
    models.Model, ReactionEvent, frozen=True, kw_only=True
):
    """One reaction of one person is gone.

    Discord does not say who took it away. It may be a moderator.
    """

    user_id: models.Snowflake
    """Whose reaction it was."""

    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    emoji: models.PartialEmoji = models.PartialEmoji()
    type: models.ReactionType = models.ReactionType.NORMAL
    burst: bool = False
    """Whether it was a super reaction, like the type `BURST`."""


class MessageReactionRemoveAll(
    models.Model, ReactionEvent, frozen=True, kw_only=True
):
    """Someone took all reactions away from a message."""

    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None = None


class MessageReactionRemoveEmoji(
    models.Model, ReactionEvent, frozen=True, kw_only=True
):
    """A bot took one emoji away from a message, whoever chose it."""

    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    emoji: models.PartialEmoji = models.PartialEmoji()
