"""Notices that Discord leaves out what people write."""

from collections.abc import Iterable
import logging
from typing import Final

from phobos import events
from phobos import intents as intents_lib
from phobos import listeners
from phobos import models
from phobos.bot import checking

_log = logging.getLogger(__name__)

_WRITTEN: Final = (models.MessageType.DEFAULT, models.MessageType.REPLY)
"""What people write. Discord makes the others, and most are empty."""


class ContentWatch:
    """Says once in the log why the messages of people have no text.

    A bot that only counts messages needs none. So this is no mistake,
    and nobody can know it before the first message.
    """

    def __init__(
        self, dispatcher: listeners.Dispatcher, *, intents: intents_lib.Intents
    ) -> None:
        """Starts before any message.

        Args:
            dispatcher: Knows who hears messages.
            intents: What Discord sends.
        """
        self._dispatcher = dispatcher
        self._own: frozenset[listeners.Handler] = frozenset()
        self._is_done = intents_lib.Intents.MESSAGE_CONTENT in intents

    def leave_out(self, handlers: Iterable[listeners.Handler]) -> None:
        """Ignores the handlers of the bot itself, such as its cache.

        What they need, the bot says at the start.
        """
        self._own = frozenset(handlers)

    def look(self, event: events.Event) -> None:
        """Takes every event, after the dispatcher has got it."""
        if (
            self._is_done
            or not isinstance(
                event, events.MessageCreate | events.MessageUpdate
            )
            or not _has_lost_its_text(event)
            or not self._is_heard(event)
        ):
            return
        self._is_done = True
        _log.info(
            "A message came without its text, because Discord sends that only "
            "with the intent MESSAGE_CONTENT. Do you need it? %s",
            checking.advise(intents_lib.Intents.MESSAGE_CONTENT),
        )

    def _is_heard(self, event: events.Event) -> bool:
        """Whether somebody wants this kind of event."""
        return any(
            isinstance(event, handler.event_type)
            # Who hears everything asks for no messages.
            and handler.event_type is not events.Event
            and handler not in self._own
            for handler in self._dispatcher.handlers
        )


def _has_lost_its_text(message: models.Message) -> bool:
    """Whether a person wrote something that is missing here.

    Discord always sends the text of direct messages, of messages with a
    mention of the bot, and of the bot's own.
    """
    is_from_person = not (message.author.bot or message.webhook_id)
    reference = message.message_reference
    is_forward = (
        reference is not None
        and reference.type == models.MessageReferenceType.FORWARD
    )
    return (
        message.guild_id is not None
        and is_from_person
        and message.type in _WRITTEN
        and not (
            message.content
            or message.embeds
            or message.attachments
            or message.components
            or message.poll
            # These have no text of their own, and Discord says so.
            or message.sticker_items
            or message.activity
            or is_forward
        )
    )
