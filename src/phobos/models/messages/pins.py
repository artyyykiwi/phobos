"""Messages that people pinned to a channel."""

import datetime

from phobos.models.basics import base
from phobos.models.messages import messages


class MessagePin(base.Model, frozen=True, kw_only=True):
    """A pinned message."""

    message: messages.Message
    pinned_at: datetime.datetime | None = None


class ChannelPins(base.Model, frozen=True, kw_only=True):
    """Up to 50 pinned messages, the newest pin first.

    It is also empty if the bot has no permission
    `READ_MESSAGE_HISTORY` in the channel.
    """

    items: tuple[MessagePin, ...] = ()
    has_more: bool = False
    """Whether there are older pins. Ask for those before the last
    `pinned_at`.
    """
