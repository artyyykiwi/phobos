"""What a bot can do with someone in a server."""

from __future__ import annotations

from collections.abc import Sequence
import datetime
from typing import TYPE_CHECKING, Final, Unpack

import msgspec

from phobos import errors
from phobos.models.basics import servers
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import roles as roles_lib
from phobos.models.users import users as users_lib

if TYPE_CHECKING:
    from phobos import permissions as permissions_lib
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import voice
    from phobos.models.guilds import members as members_lib
    from phobos.models.messages import messages as messages_lib
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs


_NOT_IN_A_CALL: Final = 10_065
"""Discord's code for a person who is in no call."""


class MemberActions(servers.GuildPartActions):
    """The methods of a member."""

    __slots__ = ()

    user: users_lib.User | None
    roles: tuple[snowflakes.Snowflake, ...]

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

    @property
    def id(self) -> snowflakes.Snowflake:
        """The same as `user_id`, so `member.id == user.id` works.

        Raises:
            errors.NotConnectedError: `user` is None, so nobody knows
                who it is.
        """
        return self.user_id

    @property
    def created_at(self) -> datetime.datetime:
        """When the person signed up. `joined_at` is about the server.

        Raises:
            errors.NotConnectedError: `user` is None, so nobody knows
                who it is.
        """
        return self.user_id.created_at

    def has_role(self, role: roles_lib.Role | int) -> bool:
        """Checks if this member has a role.

        Everybody has the role `@everyone`, also if `roles` leaves it
        out.

        Args:
            role: The role, or its ID.

        Raises:
            ValueError: This is no role. Its name is not enough.
        """
        if not _is_role(role):
            raise ValueError(
                f"has_role needs a models.Role or its ID, but this is a "
                f"{type(role).__name__}. To find a role by its name, use "
                "models.find(guild.roles, name=...)."
            )
        number = unique.find_id(role)
        return number in self.roles or number == self.guild_id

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

        Raises:
            ValueError: This is no time, such as a number of minutes.
        """
        if isinstance(until, datetime.timedelta):
            until += datetime.datetime.now(datetime.UTC)
        if not _is_end(until):
            raise ValueError(
                "timeout needs a time, such as "
                "datetime.timedelta(minutes=10), but this is "
                f"{type(until).__name__}."
            )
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
        delete_message_seconds: inputs.Maybe[
            int | datetime.timedelta
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Bans this member, so that they cannot come back.

        The bot needs the permission BAN_MEMBERS.

        Args:
            delete_message_seconds: Also delete what they wrote in this
                time before now. This is a `datetime.timedelta` or a
                number of seconds, up to 604,800, which is a week.
                Nobody can bring that back.
            reason: The text for the server's audit log.
        """
        await self._client.create_guild_ban(
            self._server,
            self.user_id,
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def fetch_voice_state(self) -> voice.VoiceState | None:
        """Asks Discord in which call this member is.

        The bot needs the permission to join that call.

        Example:
            state = await context.member.fetch_voice_state()
            if state is None:
                await context.respond("Join a call first.")

        Returns:
            Where they are, and whether they hear and speak. None if
            they are in no call.
        """
        try:
            return await self._client.get_user_voice_state(
                self._server, self.user_id
            )
        except errors.NotFoundError as error:
            if error.code != _NOT_IN_A_CALL:
                raise
            return None

    async def send(
        self,
        message: str | drafts.Draft = "",
        **parts: Unpack[drafts.MessageParts],
    ) -> messages_lib.Message:
        """Sends a direct message to this member.

        This raises `errors.ForbiddenError` if they accept none.

        Args:
            message: Text, a `layouts.Embed` or a `layouts.Message`.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        channel = await self._client.open_direct_message(self.user_id)
        return await self._client.send(channel.id, message, **parts)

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


def _is_role(value: object) -> bool:
    """Whether it can be one. Type checkers can miss a mistake."""
    return isinstance(value, roles_lib.Role | int)


def _is_end(value: object) -> bool:
    """Whether a timeout can end so. Type checkers can miss this."""
    return isinstance(value, datetime.datetime | None)


def find_user_id(user: users_lib.User | MemberActions | int) -> int:
    """Returns the ID of a person, or the ID that somebody gave."""
    return unique.find_id(user)
