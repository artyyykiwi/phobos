"""Votes in polls."""

from phobos import models
from phobos.events import base


class PollVoteEvent(base.Event):
    """Someone voted, or took a vote back.

    If a poll allows several answers, each one has an event of its own.
    These events need the intent `GUILD_MESSAGE_POLLS`, or
    `DIRECT_MESSAGE_POLLS` for direct messages.
    """

    __slots__ = ()

    user_id: models.Snowflake
    channel_id: models.Snowflake
    message_id: models.Snowflake
    guild_id: models.Snowflake | None
    answer_id: int


class MessagePollVoteAdd(
    models.Model, PollVoteEvent, frozen=True, kw_only=True
):
    """Someone chose an answer."""

    user_id: models.Snowflake
    channel_id: models.Snowflake
    message_id: models.Snowflake
    """The message with the poll."""

    guild_id: models.Snowflake | None = None
    answer_id: int
    """The `answer_id` of a `models.PollAnswer`."""


class MessagePollVoteRemove(
    models.Model, PollVoteEvent, frozen=True, kw_only=True
):
    """Someone no longer chooses an answer."""

    user_id: models.Snowflake
    channel_id: models.Snowflake
    message_id: models.Snowflake
    """The message with the poll."""

    guild_id: models.Snowflake | None = None
    answer_id: int
    """The `answer_id` of a `models.PollAnswer`."""
