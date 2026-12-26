"""Channels and threads."""

from collections.abc import Collection, Iterable
from typing import ClassVar, override

import msgspec

from phobos import events
from phobos import models
from phobos.cache import base


class Channels(base.GuildTable[models.Channel]):
    """Every channel that is not a thread."""

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {events.ChannelCreate, events.ChannelUpdate, events.ChannelDelete}
    )

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate):
            self.fill(event.id, _add_guild(event.id, event.channels))
        elif isinstance(event, events.ChannelDelete):
            if event.guild_id:
                self.remove(event.guild_id, event.id)
        elif isinstance(event, events.ChannelCreate | events.ChannelUpdate):
            if event.guild_id:
                self.put(event.guild_id, base.copy_as(models.Channel, event))


class Threads(base.GuildTable[models.Channel]):
    """Every thread that is not archived.

    Discord does not list archived ones, and they would pile up.
    """

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {
            events.ThreadCreate,
            events.ThreadUpdate,
            events.ThreadDelete,
            events.ThreadListSync,
            events.ChannelUpdate,
            events.ChannelDelete,
        }
    )

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate):
            self.fill(event.id, _add_guild(event.id, event.threads))
        elif isinstance(event, events.ThreadListSync):
            self._drop_from(event.guild_id, event.channel_ids)
            for thread in _add_guild(event.guild_id, event.threads):
                self.put(event.guild_id, thread)
        elif isinstance(event, events.ThreadDelete):
            if event.guild_id:
                self.remove(event.guild_id, event.id)
        elif isinstance(event, events.ThreadCreate | events.ThreadUpdate):
            if event.guild_id:
                self._keep(event.guild_id, base.copy_as(models.Channel, event))
        elif isinstance(event, events.ChannelDelete | events.ChannelUpdate):
            # Discord says nothing more about threads in a channel
            # that is gone or that the bot may no longer see.
            is_gone = event.is_hidden or isinstance(
                event, events.ChannelDelete
            )
            if event.guild_id and is_gone:
                self._drop_from(event.guild_id, (event.id,))

    def _keep(self, guild_id: int, thread: models.Channel) -> None:
        """Keeps a thread, unless it is in the archive."""
        if thread.thread_metadata and thread.thread_metadata.archived:
            self.remove(guild_id, thread.id)
        else:
            self.put(guild_id, thread)

    def _drop_from(
        self, guild_id: int, channel_ids: Collection[int] | None
    ) -> None:
        """Drops the threads of some channels, or of the server."""
        for thread in self.of(guild_id):
            if channel_ids is None or thread.parent_id in channel_ids:
                self.remove(guild_id, thread.id)


def _add_guild(
    guild_id: models.Snowflake, channels: Iterable[models.Channel]
) -> list[models.Channel]:
    """Adds the server, which is missing in lists."""
    return [
        msgspec.structs.replace(channel, guild_id=guild_id)
        for channel in channels
    ]
