"""Servers and their roles."""

from typing import ClassVar, override

import msgspec

from phobos import events
from phobos import models
from phobos.cache import base


class Roles(base.GuildTable[models.Role]):
    """Every role."""

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {
            events.GuildRoleCreate,
            events.GuildRoleUpdate,
            events.GuildRoleDelete,
        }
    )

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate | events.GuildUpdate):
            # Every server has at least one role. Without any,
            # Discord left the list out.
            if event.roles:
                self.fill(event.id, event.roles)
        elif isinstance(
            event, events.GuildRoleCreate | events.GuildRoleUpdate
        ):
            self.put(event.guild_id, event.role)
        elif isinstance(event, events.GuildRoleDelete):
            self.remove(event.guild_id, event.role_id)


class Guilds(base.Table[models.Guild]):
    """Every server.

    Its lists of roles and channels hold the same objects as the other
    tables, so the two never disagree. Feed those tables first.
    """

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {
            events.GuildUpdate,
            events.GuildEmojisUpdate,
            events.GuildStickersUpdate,
        }
    )

    def __init__(
        self,
        *,
        channels: base.GuildTable[models.Channel] | None,
        roles: base.GuildTable[models.Role] | None,
    ) -> None:
        """Starts empty. Without a table, the list stays empty too."""
        super().__init__({})
        self._channels = channels
        self._roles = roles

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate | events.GuildUpdate):
            self._put(base.copy_as(models.Guild, event))
        elif isinstance(event, events.GuildDelete):  # An outage.
            self._change(event.id, unavailable=True)
        elif isinstance(event, events.GuildEmojisUpdate):
            self._change(event.guild_id, emojis=event.emojis)
        elif isinstance(event, events.GuildStickersUpdate):
            self._change(event.guild_id, stickers=event.stickers)
        elif isinstance(event, events.ChannelEvent | events.RoleEvent):
            if event.guild_id in self._items:
                self._put(self._items[event.guild_id])

    @override
    def guild_ids(self) -> set[int]:
        return set(self._items)

    @override
    def forget(self, guild_id: int) -> None:
        self._items.pop(guild_id, None)

    def _change(self, guild_id: int, **fields: object) -> None:
        """Changes only these fields of a server, if it is here."""
        if guild := self._items.get(guild_id):
            self._items[guild_id] = msgspec.structs.replace(guild, **fields)

    def _put(self, guild: models.Guild) -> None:
        """Keeps a server, with its newest roles and channels."""
        channels, roles = self._channels, self._roles
        self._items[guild.id] = msgspec.structs.replace(
            guild,
            channels=channels.of(guild.id) if channels else (),
            roles=roles.of(guild.id) if roles else (),
        )
