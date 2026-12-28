"""Messages that appear, change or go away."""

from phobos import models
from phobos.events import base


class MessageEvent(base.Event):
    """Something happened to one message.

    These events need the intent `GUILD_MESSAGES`, or `DIRECT_MESSAGES`
    for direct messages.
    """

    __slots__ = ()

    id: models.Snowflake
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None


class MessageCreate(models.Message, MessageEvent, frozen=True, kw_only=True):
    """There is a new message. It has every field of a message.

    The bot's own messages come too. Compare `author.id` to skip them.
    """


class MessageUpdate(
    models.Message, MessageEvent, frozen=True, kw_only=True, weakref=True
):
    """A message changed. These are its new contents.

    It also comes when nobody edited the text, such as for a new preview
    or a pin. `edited_timestamp` says when the text last changed.
    """


class MessageDelete(
    models.Model, MessageEvent, frozen=True, kw_only=True, weakref=True
):
    """A message is gone. Only its IDs are left.

    When many go at once, `MessageDeleteBulk` comes instead.
    """

    id: models.Snowflake
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None


class MessageDeleteBulk(
    models.Model, base.Event, frozen=True, kw_only=True, weakref=True
):
    """Many messages are gone at once. Only their IDs are left."""

    ids: tuple[models.Snowflake, ...]
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
