"""Votes in polls."""

from phobos import models
from phobos.events.messages import about


class PollVoteEvent(about.AboutMessage):
    """Someone voted, or took a vote back.

    If a poll allows several answers, each one has an event of its own.
    These events need the intent `GUILD_MESSAGE_POLLS`, or
    `DIRECT_MESSAGE_POLLS` for direct messages.
    """

    __slots__ = ()

    user_id: models.Snowflake
    guild_id: models.Snowflake | None
    answer_id: int


class MessagePollVoteAdd(
    PollVoteEvent, models.Model, frozen=True, kw_only=True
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
    PollVoteEvent, models.Model, frozen=True, kw_only=True
):
    """Someone no longer chooses an answer."""

    user_id: models.Snowflake
    channel_id: models.Snowflake
    message_id: models.Snowflake
    """The message with the poll."""

    guild_id: models.Snowflake | None = None
    answer_id: int
    """The `answer_id` of a `models.PollAnswer`."""
