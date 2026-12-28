"""Exceptions: what some may do in one channel and others may not."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Self

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.guilds import guild_places
from phobos.models.guilds import member_actions
from phobos.models.guilds import roles as roles_lib
from phobos.models.users import users as users_lib

if TYPE_CHECKING:
    from phobos.models.guilds import guilds
    from phobos.models.guilds import members as members_lib

_NOTHING: Final = permissions_lib.Permissions(0)


class PermissionOverwriteType(enums.OpenEnum):
    """Whom an exception in a channel is for."""

    ROLE = 0
    MEMBER = 1


class PermissionOverwrite(base.Model, frozen=True, kw_only=True):
    """An exception: what a role or a person may do in one channel."""

    id: snowflakes.Snowflake
    """The role or the person, as `type` says. The ID of the server is
    the role that everyone has.
    """

    type: PermissionOverwriteType | None = None
    allow: permissions_lib.Permissions = permissions_lib.Permissions(0)
    deny: permissions_lib.Permissions = permissions_lib.Permissions(0)

    @classmethod
    def for_role(
        cls,
        role_id: roles_lib.Role | guilds.Guild | int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for a role, or for everyone.

        Args:
            role_id: The role, or its ID. The server means everyone.
            allow: What the role may do here.
            deny: What it may not do here.

        Raises:
            ValueError: This is a person.
        """
        number, kind = find_target(role_id)
        if kind is PermissionOverwriteType.MEMBER:
            raise ValueError(
                "for_role got a person. models.PermissionOverwrite.for_member "
                "makes an exception for one."
            )
        return cls(
            id=snowflakes.Snowflake(number),
            type=PermissionOverwriteType.ROLE,
            allow=allow,
            deny=deny,
        )

    @classmethod
    def for_member(
        cls,
        user_id: users_lib.User | members_lib.Member | int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for one person.

        Args:
            user_id: The person, or their ID.
            allow: What they may do here.
            deny: What they may not do here.

        Raises:
            ValueError: This is a role or a server.
        """
        number, kind = find_target(user_id)
        if kind is PermissionOverwriteType.ROLE:
            raise ValueError(
                "for_member got a role or a server. "
                "models.PermissionOverwrite.for_role makes an exception for "
                "one."
            )
        return cls(
            id=snowflakes.Snowflake(number),
            type=PermissionOverwriteType.MEMBER,
            allow=allow,
            deny=deny,
        )


def find_target(
    target: guilds.Guild
    | roles_lib.Role
    | users_lib.User
    | members_lib.Member
    | int,
) -> tuple[int, PermissionOverwriteType | None]:
    """Returns the ID of whoever an exception is for, and what it is.

    A server stands for the role that everyone has, because both have
    the same ID. Nobody can see what a plain ID is.
    """
    if isinstance(target, roles_lib.Role | guild_places.GuildPlaceActions):
        return target.id, PermissionOverwriteType.ROLE
    if isinstance(target, users_lib.User | member_actions.MemberActions):
        return target.id, PermissionOverwriteType.MEMBER
    return target, None
