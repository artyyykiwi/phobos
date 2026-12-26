"""What a bot can do with someone in a server."""

from __future__ import annotations

from collections.abc import Sequence
import datetime
from typing import TYPE_CHECKING

import msgspec

from phobos import errors
from phobos.models.basics import servers
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.users import users as users_lib

if TYPE_CHECKING:
    from phobos import permissions as permissions_lib
    from phobos.models.channels import channels as channels_lib
    from phobos.models.guilds import members as members_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.messages import messages as messages_lib
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs


class MemberActions(servers.GuildPartActions):
    """The methods of a member."""

    __slots__ = ()

    user: users_lib.User | None

    guild_id = servers.ServerID()
    """Its server. None if nobody can be sure of it."""

    @property
    def user_id(self) -> snowflakes.Snowflake:
        """The ID of the person.

        Raises:
            errors.NotConnectedError: `user` is None, so nobody knows
                who it is.
        """
        if self.user is None:
            raise errors.NotConnectedError(
                "This Member came without `user`, so nobody knows who it is. "
                "Use the ID of the person instead."
            )
        return self.user.id

    async def fetch(self) -> members_lib.Member:
        """Asks Discord for this member as they are now.

        If they have left, this raises `errors.NotFoundError`.
        """
        return await self._client.get_guild_member(self._server, self.user_id)

    async def edit(
        self,
        *,
        nick: inputs.Maybe[str | None] = msgspec.UNSET,
        roles: inputs.Maybe[
            Sequence[roles_lib.Role | int] | None
        ] = msgspec.UNSET,
        communication_disabled_until: inputs.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        mute: inputs.Maybe[bool | None] = msgspec.UNSET,
        deaf: inputs.Maybe[bool | None] = msgspec.UNSET,
        flags: inputs.Maybe[
            members_lib.GuildMemberFlags | None
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> members_lib.Member:
        """Changes this member: their name, roles, voice or a timeout.

        The bot cannot change people whose highest role is above its
        own.

        Args:
            nick: Their name in this server. None removes it. Needs
                MANAGE_NICKNAMES.
            roles: All their roles from now on, so put the old ones in
                it too. For one role, use `add_role`. Needs
                MANAGE_ROLES.
            communication_disabled_until: A timeout: until then they
                cannot write or speak. It can be up to 28 days away, and
                None ends it. Needs MODERATE_MEMBERS.
            channel_id: The call to move them to. None throws them out
                of the call. Needs MOVE_MEMBERS, and CONNECT in the new
                call.
            mute: Whether nobody can hear them in the call that they are
                in. Needs MUTE_MEMBERS.
            deaf: Whether they can hear nobody in the call that they are
                in. Needs DEAFEN_MEMBERS.
            flags: All flags together, also the old ones. Needs
                MANAGE_GUILD, or MANAGE_ROLES, or all three of
                MODERATE_MEMBERS, KICK_MEMBERS and BAN_MEMBERS.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild_member(
            self._server,
            self.user_id,
            nick=nick,
            roles=unique.find_ids(roles),
            communication_disabled_until=communication_disabled_until,
            channel_id=channel_id,
            mute=mute,
            deaf=deaf,
            flags=flags,
            reason=reason,
        )

    async def add_role(
        self, role: roles_lib.Role | int, *, reason: str | None = None
    ) -> None:
        """Gives a role to this member.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.

        Args:
            role: The role, or its ID.
            reason: The text for the server's audit log.
        """
        await self._client.add_guild_member_role(
            self._server,
            self.user_id,
            unique.find_id(role),
            reason=reason,
        )

    async def remove_role(
        self, role: roles_lib.Role | int, *, reason: str | None = None
    ) -> None:
        """Takes a role from this member.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.

        Args:
            role: The role, or its ID.
            reason: The text for the server's audit log.
        """
        await self._client.remove_guild_member_role(
            self._server,
            self.user_id,
            unique.find_id(role),
            reason=reason,
        )

    async def timeout(
        self,
        until: datetime.datetime | datetime.timedelta | None,
        *,
        reason: str | None = None,
    ) -> members_lib.Member:
        """Stops this member from writing and speaking for a while.

        The bot needs the permission MODERATE_MEMBERS.

        Args:
            until: The end of it, or how long it lasts, up to 28 days.
                None ends a timeout.
            reason: The text for the server's audit log.
        """
        if isinstance(until, datetime.timedelta):
            until += datetime.datetime.now(datetime.UTC)
        return await self.edit(
            communication_disabled_until=until, reason=reason
        )

    async def move_to(
        self,
        channel: channels_lib.Channel | int | None,
        *,
        reason: str | None = None,
    ) -> members_lib.Member:
        """Moves this member from one call to another.

        They must be in a call already. The bot needs the permission
        MOVE_MEMBERS, and CONNECT in the new call.

        Args:
            channel: The voice channel, or its ID. None throws them out
                of the call.
            reason: The text for the server's audit log.
        """
        channel_id = None if channel is None else unique.find_id(channel)
        return await self.edit(channel_id=channel_id, reason=reason)

    async def kick(self, *, reason: str | None = None) -> None:
        """Kicks this member out of the server.

        They can come back with an invite. `ban` stops that.

        The bot needs the permission KICK_MEMBERS.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.remove_guild_member(
            self._server, self.user_id, reason=reason
        )

    async def ban(
        self,
        *,
        delete_message_seconds: inputs.Maybe[int] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Bans this member, so that they cannot come back.

        The bot needs the permission BAN_MEMBERS.

        Args:
            delete_message_seconds: Also delete what they wrote in the
                last seconds, up to 604,800, which is a week. Nobody can
                bring that back.
            reason: The text for the server's audit log.
        """
        await self._client.create_guild_ban(
            self._server,
            self.user_id,
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def send(self, message: str | drafts.Draft) -> messages_lib.Message:
        """Sends a direct message to this member.

        This raises `errors.ForbiddenError` if they accept none.

        Args:
            message: Text or a `layouts.Message`.
        """
        channel = await self._client.open_direct_message(self.user_id)
        return await self._client.send(channel.id, message)

    async def fetch_permissions(self) -> permissions_lib.Permissions:
        """Returns what this member may do in the server.

        A channel can have other rules. `fetch_channel_permissions`
        knows them.
        """
        return await self._client.get_guild_member_permissions(
            self._server, self.user_id
        )

    async def fetch_channel_permissions(
        self, channel: channels_lib.Channel | int
    ) -> permissions_lib.Permissions:
        """Returns what this member may do in a channel.

        A thread has the permissions of its channel.

        Args:
            channel: The channel, or its ID.
        """
        return await self._client.fetch_permissions(
            unique.find_id(channel), self.user_id
        )


def find_user_id(user: users_lib.User | MemberActions | int) -> int:
    """Returns the ID of a person, or the ID that somebody gave."""
    if isinstance(user, int):
        return user
    return user.id if isinstance(user, users_lib.User) else user.user_id
