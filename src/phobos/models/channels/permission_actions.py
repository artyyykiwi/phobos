"""What a bot can do with the exceptions of a channel."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import msgspec

from phobos import permissions as permissions_lib
from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.channels import overwrites

if TYPE_CHECKING:
    from phobos.models.channels import channels as channels_lib
    from phobos.models.guilds import guilds
    from phobos.models.guilds import members as members_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.sending import inputs
    from phobos.models.users import users as users_lib

_NOTHING: Final = permissions_lib.Permissions(0)


class PermissionActions(connected.Connected):
    """The methods of a channel about who may do what in it."""

    __slots__ = ()

    id: snowflakes.Snowflake

    @property
    def is_thread(self) -> bool:
        """Whether this is a thread, which has no exceptions."""
        raise NotImplementedError

    async def change_permissions(
        self,
        target: guilds.Guild
        | roles_lib.Role
        | users_lib.User
        | members_lib.Member
        | int,
        *,
        type: overwrites.PermissionOverwriteType | None = None,
        allow: permissions_lib.Permissions = _NOTHING,
        deny: permissions_lib.Permissions = _NOTHING,
        clear: permissions_lib.Permissions = _NOTHING,
        reason: str | None = None,
    ) -> None:
        """Changes what some may do in this channel, and keeps the rest.

        It first asks Discord for the old exception. What you do not
        name stays in it. So a private channel stays private when you
        lock it:

            silence = permissions.Permissions.SEND_MESSAGES
            await channel.change_permissions(guild, deny=silence)
            await channel.change_permissions(guild, clear=silence)

        If nothing is left, the exception stays in the channel, but it
        is empty and does nothing. `remove_permissions` takes it away.
        If two changes for the same target run at the same moment, one
        can be lost. The bot can only allow or forbid what it may do
        itself.

        The bot needs the permissions VIEW_CHANNEL and MANAGE_ROLES.

        Args:
            target: The role or the person. The server itself stands for
                everyone, as an object or an ID. For any other ID, say
                in `type` what it is.
            type: Whether the ID is a role or a person.
            allow: What they may do from now on, whatever their roles
                say.
            deny: What they may not do from now on.
            clear: What is neither allowed nor forbidden from now on, so
                that their roles decide again.
            reason: The text for the server's audit log.

        Raises:
            ValueError: You name no permission, or one of them twice. Or
                `target` is an ID, and there is no `type`. Or this is a
                thread, which has no exceptions of its own.
        """
        _check(allow, deny, clear)
        channel = await self._client.get_channel(self.id)
        number, kind = _read_target(target, type, channel)
        old = _find_exception(channel, number)
        new = msgspec.structs.replace(
            old,
            allow=_change(old.allow, allow, deny | clear),
            deny=_change(old.deny, deny, allow | clear),
        )
        # An exception that says nothing must not appear out of nowhere.
        if new != old:
            await self._client.edit_channel_permissions(
                self.id,
                number,
                type=kind,
                allow=new.allow,
                deny=new.deny,
                reason=reason,
            )

    async def set_permissions(
        self,
        target: guilds.Guild
        | roles_lib.Role
        | users_lib.User
        | members_lib.Member
        | int,
        *,
        type: overwrites.PermissionOverwriteType | None = None,
        allow: inputs.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        deny: inputs.Maybe[permissions_lib.Permissions] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Replaces what some may do in this channel.

        What was in the old exception for them is gone. In a private
        channel, that can let everyone in. To keep the rest, use
        `change_permissions`.

        The bot can only allow or forbid what it may do itself. It needs
        the permission MANAGE_ROLES.

        Args:
            target: The role or the person. The server itself stands for
                everyone, as an object or an ID. For any other ID, say
                in `type` what it is.
            type: Whether the ID is a role or a person.
            allow: What they may do. Without it, nothing extra.
            deny: What they may not do. Without it, nothing is
                forbidden.
            reason: The text for the server's audit log.

        Raises:
            ValueError: `target` is an ID, and there is no `type`. Or
                this is a thread, which has no exceptions of its own.
        """
        number, kind = _read_target(target, type, self)
        await self._client.edit_channel_permissions(
            self.id,
            number,
            type=kind,
            allow=allow,
            deny=deny,
            reason=reason,
        )

    async def remove_permissions(
        self,
        target: guilds.Guild
        | roles_lib.Role
        | users_lib.User
        | members_lib.Member
        | int,
        *,
        reason: str | None = None,
    ) -> None:
        """Removes the exception for a role or a person in this channel.

        The bot needs the permission MANAGE_ROLES.

        Args:
            target: The role or the person, or their ID. The server
                itself stands for everyone.
            reason: The text for the server's audit log.
        """
        number, _ = overwrites.find_target(target)
        await self._client.delete_channel_permission(
            self.id, number, reason=reason
        )


def _check(
    allow: permissions_lib.Permissions,
    deny: permissions_lib.Permissions,
    clear: permissions_lib.Permissions,
) -> None:
    """Refuses a change that says nothing, or two things at once."""
    if not allow | deny | clear:
        raise ValueError(
            "Say what changes: allow=, deny= or clear=, with something such "
            "as permissions.Permissions.SEND_MESSAGES."
        )
    twice = (allow & deny) | (allow & clear) | (deny & clear)
    if twice:
        # What is newer than Phobos has no name.
        name = twice.name or int(twice)
        raise ValueError(f"Only one of allow, deny and clear can have {name}.")


def _read_target(
    target: guilds.Guild
    | roles_lib.Role
    | users_lib.User
    | members_lib.Member
    | int,
    type: overwrites.PermissionOverwriteType | None,
    channel: PermissionActions,
) -> tuple[int, overwrites.PermissionOverwriteType]:
    """Returns the ID of the target, and whether it is a role.

    Raises:
        ValueError: Nobody can tell what the ID is, or this is a thread.
    """
    if channel.is_thread:
        raise ValueError(
            "A thread has no permissions of its own. It takes those of its "
            "channel, and `parent_id` is the ID of that one."
        )
    number, known = overwrites.find_target(target)
    snowflakes.check_id(number)
    kind = type if known is None else known
    if kind is None and number == connected.find_guild_id(channel):
        kind = overwrites.PermissionOverwriteType.ROLE
    if kind is None:
        raise ValueError(
            f"{number} can be a role or a person. Give the object, "
            "or type=models.PermissionOverwriteType.ROLE or MEMBER."
        )
    return number, kind


def _change(
    old: permissions_lib.Permissions,
    more: permissions_lib.Permissions,
    less: permissions_lib.Permissions,
) -> permissions_lib.Permissions:
    """Adds some permissions and takes others away.

    With `~`, a flag loses what is newer than Phobos. A number does not.
    """
    return permissions_lib.Permissions(int(old | more) & ~int(less))


def _find_exception(
    channel: channels_lib.Channel, number: int
) -> overwrites.PermissionOverwrite:
    """Returns the exception for a target, or an empty one."""
    for one in channel.permission_overwrites:
        if one.id == number:
            return one
    return overwrites.PermissionOverwrite(id=snowflakes.Snowflake(number))
