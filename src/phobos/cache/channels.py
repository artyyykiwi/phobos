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
            events.ThreadMemberUpdate,
            events.ThreadMembersUpdate,
            events.ChannelUpdate,
            events.ChannelDelete,
        }
    )

    def __init__(self) -> None:
        """Starts empty."""
        super().__init__()
        self._bot_id: int | None = None

    @override
    def feed(self, event: events.Event) -> None:
        if isinstance(event, events.Ready):
            self._bot_id = event.user.id
        super().feed(event)

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate):
            self.fill(event.id, _add_guild(event.id, event.threads))
        elif isinstance(event, events.ThreadListSync):
            self._sync(event)
        elif isinstance(event, events.ThreadDelete):
            if event.guild_id:
                self.remove(event.guild_id, event.id)
        elif isinstance(event, events.ThreadCreate | events.ThreadUpdate):
            if event.guild_id:
                self._update(event.guild_id, event)
        elif isinstance(event, events.ThreadMembersUpdate):
            if thread := self._items.get(event.id):
                self._count(event, thread)
        elif isinstance(event, events.ThreadMemberUpdate):
            if event.id and (thread := self._items.get(event.id)):
                bot = base.copy_as(models.ThreadMember, event)
                self._keep(event.guild_id, thread, bot)
        elif isinstance(event, events.ChannelDelete | events.ChannelUpdate):
            # Discord says nothing more about threads in a channel
            # that is gone or that the bot may no longer see.
            is_gone = event.is_hidden or isinstance(
                event, events.ChannelDelete
            )
            if event.guild_id and is_gone:
                self._drop_from(event.guild_id, (event.id,))

    def _sync(self, event: events.ThreadListSync) -> None:
        """Takes the list of threads that the bot can see now."""
        self._drop_from(event.guild_id, event.channel_ids)
        bot_in = {member.id: member for member in event.members}
        for thread in _add_guild(event.guild_id, event.threads):
            bot = bot_in.get(thread.id, thread.member)
            self._keep(event.guild_id, thread, bot)

    def _update(
        self, guild_id: int, event: events.ThreadCreate | events.ThreadUpdate
    ) -> None:
        """Keeps a thread as it is now, unless it is in the archive."""
        if event.thread_metadata and event.thread_metadata.archived:
            self.remove(guild_id, event.id)
            return
        old = self._items.get(event.id)
        # A change does not say whether the bot is in it.
        bot = event.member or (old.member if old else None)
        self._keep(guild_id, base.copy_as(models.Channel, event), bot)

    def _count(
        self, event: events.ThreadMembersUpdate, thread: models.Channel
    ) -> None:
        """Notes how many are in a thread, and whether the bot is."""
        is_bot_out = self._bot_id in event.removed_member_ids
        if is_bot_out and thread.type == models.ChannelType.PRIVATE_THREAD:
            # Nothing more comes about it. Only a bot that manages
            # threads still sees it, and the next change brings it back.
            self.remove(event.guild_id, event.id)
            return
        bot = None if is_bot_out else thread.member
        for each in event.added_members:
            if each.user_id == self._bot_id:
                bot = each
        thread = msgspec.structs.replace(
            thread, member_count=event.member_count
        )
        self._keep(event.guild_id, thread, bot)

    def _keep(
        self,
        guild_id: int,
        thread: models.Channel,
        bot: models.ThreadMember | None,
    ) -> None:
        """Keeps a thread, with what is known about the bot in it."""
        self.put(guild_id, msgspec.structs.replace(thread, member=bot))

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
