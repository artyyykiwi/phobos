"""Exceptions: what some may do in one channel and others may not."""

from typing import Final, Self

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes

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
        role_id: int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for a role, or for everyone.

        Args:
            role_id: The role. The ID of the server means everyone.
            allow: What the role may do here.
            deny: What it may not do here.
        """
        return cls(
            id=snowflakes.Snowflake(role_id),
            type=PermissionOverwriteType.ROLE,
            allow=allow,
            deny=deny,
        )

    @classmethod
    def for_member(
        cls,
        user_id: int,
        *,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
    ) -> Self:
        """Makes an exception for one person.

        Args:
            user_id: The person.
            allow: What they may do here.
            deny: What they may not do here.
        """
        return cls(
            id=snowflakes.Snowflake(user_id),
            type=PermissionOverwriteType.MEMBER,
            allow=allow,
            deny=deny,
        )
