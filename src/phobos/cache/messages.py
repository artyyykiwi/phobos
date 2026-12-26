"""The newest messages."""

import collections
from collections.abc import Callable
from typing import ClassVar, override

from phobos import events
from phobos.cache import base

type SeenMessage = events.MessageCreate | events.MessageUpdate
"""A message as it came, because only the event names its server."""


class Messages(base.Table[SeenMessage]):
    """The newest messages of all channels together, oldest first."""

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {
            events.MessageCreate,
            events.MessageUpdate,
            events.MessageDelete,
            events.MessageDeleteBulk,
            events.ChannelDelete,
            events.ThreadDelete,
        }
    )

    def __init__(self, most: int) -> None:
        """Keeps at most this many."""
        # Unlike a `dict`, this finds its oldest entry at once.
        self._messages = collections.OrderedDict[int, SeenMessage]()
        super().__init__(self._messages)
        self._most = most

    @override
    def learn(self, event: events.Event) -> None:
        match event:
            case events.MessageCreate():
                self._messages[event.id] = event
                if len(self._messages) > self._most:
                    self._messages.popitem(last=False)
            case events.MessageUpdate() if event.id in self._messages:
                self._messages[event.id] = event
            case events.MessageDelete():
                self._messages.pop(event.id, None)
            case events.MessageDeleteBulk():
                for message_id in event.ids:
                    self._messages.pop(message_id, None)
            case events.ChannelDelete() | events.ThreadDelete():
                channel_id = event.id
                self._drop(lambda each: each.channel_id == channel_id)
            case _:
                pass

    @override
    def guild_ids(self) -> set[int]:
        return {
            message.guild_id
            for message in self._messages.values()
            if message.guild_id
        }

    @override
    def forget(self, guild_id: int) -> None:
        self._drop(lambda message: message.guild_id == guild_id)

    def _drop(self, is_gone: Callable[[SeenMessage], bool]) -> None:
        """Drops all messages for which this is true."""
        gone = [key for key, each in self._messages.items() if is_gone(each)]
        for message_id in gone:
            del self._messages[message_id]
