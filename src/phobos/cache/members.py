"""The people in each server."""

from collections.abc import Mapping
import types
from typing import ClassVar, override

import msgspec

from phobos import events
from phobos import models
from phobos.cache import base


class Members(base.Table[Mapping[int, models.Member]]):
    """The members of each server, by the ID of the person."""

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {
            events.GuildMemberAdd,
            events.GuildMemberUpdate,
            events.GuildMemberRemove,
            events.GuildMembersChunk,
            events.GuildRoleDelete,
            events.UserUpdate,
        }
    )

    def __init__(self) -> None:
        """Starts empty."""
        super().__init__({})
        self._people: dict[int, dict[int, models.Member]] = {}

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate):
            self.forget(event.id)
            for member in event.members:
                self._put(event.id, member)
        elif isinstance(
            event, events.GuildMemberAdd | events.GuildMemberUpdate
        ):
            self._put(event.guild_id, base.copy_as(models.Member, event))
        elif isinstance(event, events.GuildMemberRemove):
            if event.user:
                people = self._people.get(event.guild_id, {})
                people.pop(event.user.id, None)
        elif isinstance(event, events.GuildMembersChunk):
            for member in event.members:
                self._put(event.guild_id, member)
        elif isinstance(event, events.UserUpdate):
            self._rename(base.copy_as(models.User, event))
        elif isinstance(event, events.GuildRoleDelete):
            self._take_role(event.guild_id, event.role_id)

    @override
    def guild_ids(self) -> set[int]:
        return set(self._people)

    @override
    def forget(self, guild_id: int) -> None:
        self._people.pop(guild_id, None)
        self._items.pop(guild_id, None)

    def _put(self, guild_id: int, member: models.Member) -> None:
        """Adds someone, or replaces what was known."""
        if member.user is None:
            return
        user_id = member.user.id
        people = self._people.setdefault(guild_id, {})
        if guild_id not in self._items:
            self._items[guild_id] = types.MappingProxyType(people)
        if old := people.get(user_id):
            # A change may leave these two out, and never sends null.
            member = msgspec.structs.replace(
                member,
                mute=old.mute if member.mute is None else member.mute,
                deaf=old.deaf if member.deaf is None else member.deaf,
            )
        people[user_id] = member

    def _rename(self, user: models.User) -> None:
        """Changes someone in every server. Only the bot needs it."""
        for people in self._people.values():
            if user.id in people:
                people[user.id] = msgspec.structs.replace(
                    people[user.id], user=user
                )

    def _take_role(self, guild_id: int, role_id: int) -> None:
        """Takes a deleted role from everyone who had it."""
        people = self._people.get(guild_id, {})
        for user_id, member in people.items():
            if role_id in member.roles:
                roles = tuple(each for each in member.roles if each != role_id)
                people[user_id] = msgspec.structs.replace(member, roles=roles)
