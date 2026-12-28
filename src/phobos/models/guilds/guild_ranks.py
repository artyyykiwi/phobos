"""Who stands above whom in a server, and what somebody may do in it.

All of it comes from what the server and the member hold already, so
nothing here asks Discord. An old object gives an old answer.
"""

from typing import Final

from phobos import errors
from phobos import permissions as permissions_lib
from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.guilds import members as members_lib
from phobos.models.guilds import roles as roles_lib

_EVERYTHING: Final = ~permissions_lib.Permissions(0)

_IN_A_TIMEOUT: Final = (
    permissions_lib.Permissions.VIEW_CHANNEL
    | permissions_lib.Permissions.READ_MESSAGE_HISTORY
)
"""All other permissions rest until the timeout ends."""


class GuildRankActions(connected.Server):
    """The questions about roles that a server can answer itself.

    A server without its roles or its owner raises an error. A wrong yes
    or no here could give somebody power over others.
    """

    __slots__ = ()

    id: snowflakes.Snowflake
    owner_id: snowflakes.Snowflake | None
    roles: tuple[roles_lib.Role, ...]

    def find_roles(self, member: members_lib.Member) -> list[roles_lib.Role]:
        """Returns the roles of a member, the highest first.

        `@everyone` is always there, as the last one.

        Example:
            highest = guild.find_roles(member)[0]

        Args:
            member: Somebody in this server.

        Raises:
            errors.NotConnectedError: The server does not know all the
                roles, because it is old or only a part of one.
            ValueError: This is no member, or one from another server.
        """
        if not _is_member(member):
            raise ValueError(
                f"{type(member).__name__} is no models.Member, and only a "
                "member has roles. `await guild.fetch_member(...)` returns "
                "the member behind a user or an ID."
            )
        known = self._find_known_roles()
        home = connected.find_guild_id(member)
        if home is not None and home != self.id:
            raise ValueError(
                "This member is from another server, so their roles mean "
                "nothing here."
            )
        found = [known[self.id]]
        for role_id in member.roles:
            if role_id not in known:
                raise self._cannot_act(
                    f"does not know the role {int(role_id)} of this member",
                    "It is older than the role. `await guild.fetch()` returns "
                    "the server as it is now.",
                )
            found.append(known[role_id])
        return sorted(found, key=self._rank, reverse=True)

    def outranks(
        self,
        first: members_lib.Member,
        second: members_lib.Member | roles_lib.Role,
    ) -> bool:
        """Whether a member stands above another one, or above a role.

        The owner stands above all others. For everybody else, the
        highest role counts. Nobody stands above themselves, or above
        somebody with the same highest role.

        It is only about the order of the roles, and not about
        permissions. In a command, `context.check_rank` does the rest.

        Example:
            if guild.outranks(moderator, member):
                await member.kick()

        Args:
            first: Who should stand above.
            second: The other member, or the role.

        Raises:
            errors.NotConnectedError: The server does not know all the
                roles or its owner, because it is old or only a part of
                one. Or a member came without `user`.
            ValueError: One of them is no member and no role, or it is
                from another server.
        """
        owner_id = self._find_owner_id()
        mine = self.find_roles(first)[0]
        if isinstance(second, roles_lib.Role):
            theirs = self._find_known_roles().get(second.id)
            if theirs is None:
                raise ValueError(
                    f"This server has no role with the ID {int(second.id)}. "
                    "It is from another server, it is gone, or it is newer "
                    "than this object. `await guild.fetch()` returns the "
                    "server as it is now."
                )
        else:
            theirs = self.find_roles(second)[0]
            if second.user_id in {owner_id, first.user_id}:
                return False
        if first.user_id == owner_id:
            return True
        return self._rank(mine) > self._rank(theirs)

    def find_permissions(
        self, member: members_lib.Member
    ) -> permissions_lib.Permissions:
        """Adds up what a member may do in this server.

        The owner and administrators may do everything. In a timeout,
        all others can only see channels and read old messages.

        A channel can have other rules, and this knows nothing of them.
        `member.fetch_channel_permissions` asks Discord about one.

        Example:
            allowed = guild.find_permissions(member)
            if allowed.allows(permissions.Permissions.KICK_MEMBERS):
                ...

        Args:
            member: Somebody in this server.

        Raises:
            errors.NotConnectedError: The server does not know all the
                roles or its owner, because it is old or only a part of
                one. Or the member came without `user`.
            ValueError: This is no member, or one from another server.
        """
        owner_id = self._find_owner_id()
        found = permissions_lib.Permissions(0)
        for role in self.find_roles(member):
            found |= role.permissions
        is_admin = permissions_lib.Permissions.ADMINISTRATOR in found
        if is_admin or member.user_id == owner_id:
            return _EVERYTHING
        return found & _IN_A_TIMEOUT if member.is_timed_out else found

    def _find_known_roles(self) -> dict[int, roles_lib.Role]:
        """Returns all roles by their ID.

        Raises:
            errors.NotConnectedError: They are not here. Every server
                has `@everyone`, so without it, others can miss too.
        """
        known: dict[int, roles_lib.Role] = {
            role.id: role for role in self.roles
        }
        if self.id not in known:
            raise self._miss("its roles")
        return known

    def _find_owner_id(self) -> snowflakes.Snowflake:
        """Returns the owner.

        Raises:
            errors.NotConnectedError: Nobody knows who it is.
        """
        if self.owner_id is None:
            raise self._miss("its owner")
        return self.owner_id

    def _miss(self, what: str) -> errors.PhobosError:
        """Says that this is only a part of a server."""
        return self._cannot_act(
            f"came without {what}",
            "Ask for the whole server with `await guild.fetch()`.",
        )

    def _rank(self, role: roles_lib.Role) -> tuple[bool, int, int]:
        """Returns what to compare. More is higher.

        Two roles can have the same position. Then the older one, with
        the lower ID, is higher. But nothing is below `@everyone`, which
        is the oldest of all.
        """
        return role.id != self.id, role.position, -role.id


def _is_member(value: object) -> bool:
    """Whether this is one. Type checkers can miss a mistake."""
    return isinstance(value, members_lib.Member)
