"""What every part of the cache has in common."""

import abc
import collections
from collections.abc import Iterable, Mapping
import types
from typing import ClassVar, override

from phobos import events
from phobos import models


class Table[T](abc.ABC):
    """Everything of one kind, such as all channels."""

    hears: ClassVar[frozenset[type[events.Event]]]
    """The events that it needs, besides those about whole servers."""

    def __init__(self, items: dict[int, T]) -> None:
        """Keeps the things in this `dict`."""
        self._items = items
        self.view: Mapping[int, T] = types.MappingProxyType(items)
        """The same things for people, who may only read."""

    def feed(self, event: events.Event) -> None:
        """Learns from one event."""
        if isinstance(event, events.GuildDelete) and not event.unavailable:
            self.forget(event.id)
        elif isinstance(event, events.Ready):
            # While the bot was away, it may have left a server. Discord
            # does not tell that in any other way.
            known = {guild.id for guild in event.guilds}
            for guild_id in self.guild_ids() - known:
                if _belongs_to(event.shard, guild_id):
                    self.forget(guild_id)
        else:
            self.learn(event)

    @abc.abstractmethod
    def learn(self, event: events.Event) -> None:
        """Follows an event about something in a server."""

    @abc.abstractmethod
    def guild_ids(self) -> set[int]:
        """Returns every server of which something is here."""

    @abc.abstractmethod
    def forget(self, guild_id: int) -> None:
        """Drops everything of a server."""


class PeopleTable[T](Table[Mapping[int, T]]):
    """One thing for each person, sorted by server."""

    def __init__(self) -> None:
        """Starts empty."""
        super().__init__({})
        self._people: dict[int, dict[int, T]] = {}

    def of(self, guild_id: int) -> dict[int, T]:
        """Returns the people of one server, to change them.

        From then on, the server is here, also without anybody in it.
        """
        if guild_id not in self._people:
            self._people[guild_id] = {}
            self._items[guild_id] = types.MappingProxyType(
                self._people[guild_id]
            )
        return self._people[guild_id]

    def remove(self, guild_id: int, user_id: int) -> None:
        """Drops someone, if they are here."""
        self._people.get(guild_id, {}).pop(user_id, None)

    @override
    def guild_ids(self) -> set[int]:
        return set(self._people)

    @override
    def forget(self, guild_id: int) -> None:
        self._people.pop(guild_id, None)
        self._items.pop(guild_id, None)


class GuildTable[T: models.Channel | models.Role](Table[T]):
    """Things with an ID of their own, sorted by server."""

    def __init__(self) -> None:
        """Starts empty."""
        super().__init__({})
        self._by_guild = collections.defaultdict[int, dict[int, T]](dict)

    def of(self, guild_id: int) -> tuple[T, ...]:
        """Returns everything of one server."""
        return tuple(self._by_guild.get(guild_id, {}).values())

    def put(self, guild_id: int, item: T) -> None:
        """Adds something, or replaces it."""
        self._items[item.id] = self._by_guild[guild_id][item.id] = item

    def remove(self, guild_id: int, item_id: int) -> None:
        """Drops something, if it is here."""
        self._items.pop(item_id, None)
        self._by_guild[guild_id].pop(item_id, None)

    def fill(self, guild_id: int, items: Iterable[T]) -> None:
        """Replaces everything of one server."""
        self.forget(guild_id)
        for item in items:
            self.put(guild_id, item)

    @override
    def guild_ids(self) -> set[int]:
        return set(self._by_guild)

    @override
    def forget(self, guild_id: int) -> None:
        for item_id in self._by_guild.pop(guild_id, ()):
            del self._items[item_id]


def _belongs_to(shard: tuple[int, int] | None, guild_id: int) -> bool:
    """Whether this connection has the server, by Discord's rule."""
    return shard is None or (guild_id >> 22) % shard[1] == shard[0]
