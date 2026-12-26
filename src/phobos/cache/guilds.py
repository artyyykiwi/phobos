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
        match event:
            case events.GuildCreate() | events.GuildUpdate() if event.roles:
                # Every server has at least one role. Without any,
                # Discord left the list out.
                self.fill(event.id, event.roles)
            case events.GuildRoleCreate() | events.GuildRoleUpdate():
                self.put(event.guild_id, event.role)
            case events.GuildRoleDelete():
                self.remove(event.guild_id, event.role_id)
            case _:
                pass


class Guilds(base.Table[models.Guild]):
    """Every server.

    Its lists of roles and channels hold the same objects as the other
    tables, so the two never disagree. Feed those tables first.
    """

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {events.GuildUpdate}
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
        match event:
            case events.GuildCreate() | events.GuildUpdate():
                self._put(base.copy_as(models.Guild, event))
            case events.GuildDelete() if event.id in self._items:
                # An outage. Everything else stays as it was.
                self._items[event.id] = msgspec.structs.replace(
                    self._items[event.id], unavailable=True
                )
            case events.ChannelEvent() | events.RoleEvent() if (
                event.guild_id in self._items
            ):
                self._put(self._items[event.guild_id])
            case _:
                pass

    @override
    def guild_ids(self) -> set[int]:
        return set(self._items)

    @override
    def forget(self, guild_id: int) -> None:
        self._items.pop(guild_id, None)

    def _put(self, guild: models.Guild) -> None:
        """Keeps a server, with its newest roles and channels."""
        channels, roles = self._channels, self._roles
        self._items[guild.id] = msgspec.structs.replace(
            guild,
            channels=channels.of(guild.id) if channels else (),
            roles=roles.of(guild.id) if roles else (),
        )
