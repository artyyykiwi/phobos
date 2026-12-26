"""The calls about the members of a server."""

from collections.abc import AsyncGenerator, Sequence
import datetime

import msgspec

from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import replies
from phobos.restful import values


class MemberMethods(base.Caller):
    """The calls about the members of a server."""

    async def get_guild_member(
        self, guild_id: int, user_id: int
    ) -> models.Member:
        """Returns a member of a server.

        If the person is not there, this raises `errors.NotFoundError`.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/members/{user_id:d}"
            ),
            models.Member,
        )

    async def list_guild_members(
        self,
        guild_id: int,
        *,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Member]:
        """Returns some members of a server, by their ID.

        The app needs the Server Members Intent for this.
        `guild_members` reads all of them.

        Args:
            guild_id: The server.
            after: Only people with a larger ID than this one.
            limit: How many, up to 1,000. It is only 1 without this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/members",
                query=values.given(after=after, limit=limit),
            ),
            list[models.Member],
        )

    def guild_members(
        self, guild_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Member]:
        """Reads all members of a server, by their ID.

        The app needs the Server Members Intent for this.

        Args:
            guild_id: The server.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.list_guild_members(
                guild_id, after=after, limit=limit
            ),
            lambda page: page,
            lambda member: member.user.id if member.user else None,
            size=1000,
            most=most,
            start=0,
        )

    async def search_guild_members(
        self,
        guild_id: int,
        *,
        query: str,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Member]:
        """Finds members by the first letters of their name.

        Args:
            guild_id: The server.
            query: How the name of the person or their nickname starts.
            limit: How many, up to 1,000. It is only 1 without this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/members/search",
                query=values.given(query=query, limit=limit),
            ),
            list[models.Member],
        )

    async def get_guild_member_permissions(
        self, guild_id: int, user_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a member may do in a server.

        A channel can have other rules. `fetch_permissions` knows them.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/permissions/member/{user_id:d}"
            ),
            models.ComputedPermissions,
        ).permissions

    async def add_guild_member(
        self,
        guild_id: int,
        user_id: int,
        *,
        access_token: models.Secret,
        nick: values.Maybe[str] = msgspec.UNSET,
        roles: values.Maybe[Sequence[int]] = msgspec.UNSET,
        mute: values.Maybe[bool] = msgspec.UNSET,
        deaf: values.Maybe[bool] = msgspec.UNSET,
    ) -> models.Member | None:
        """Puts a person into a server, if they allowed that before.

        Without an answer, the person was there already. The options
        after the token need the same permissions as in
        `modify_guild_member`.

        The bot needs the permission CREATE_INSTANT_INVITE.

        Args:
            guild_id: The server.
            user_id: The person.
            access_token: What the person gave your website through
                OAuth2, with the scope `guilds.join`.
            nick: Their name in this server.
            roles: The roles that they get.
            mute: Whether nobody can hear them in a call.
            deaf: Whether they can hear nobody in a call.
        """
        return replies.read_if_any(
            await self.request(
                "PUT",
                f"/guilds/{guild_id:d}/members/{user_id:d}",
                json=values.given(
                    access_token=access_token,
                    nick=nick,
                    roles=values.snowflakes(roles),
                    mute=mute,
                    deaf=deaf,
                ),
            ),
            models.Member,
        )

    async def modify_guild_member(
        self,
        guild_id: int,
        user_id: int,
        *,
        nick: values.Maybe[str | None] = msgspec.UNSET,
        roles: values.Maybe[Sequence[int] | None] = msgspec.UNSET,
        communication_disabled_until: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        channel_id: values.Maybe[int | None] = msgspec.UNSET,
        mute: values.Maybe[bool | None] = msgspec.UNSET,
        deaf: values.Maybe[bool | None] = msgspec.UNSET,
        flags: values.Maybe[models.GuildMemberFlags | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Member:
        """Changes a member: their name, roles, voice or a timeout.

        The bot cannot change people whose highest role is above its
        own.

        Args:
            guild_id: The server.
            user_id: The person.
            nick: Their name in this server. None removes it. Needs
                MANAGE_NICKNAMES.
            roles: All their roles from now on, so put the old ones in
                it too. For one role, use `add_guild_member_role`. Needs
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
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/members/{user_id:d}",
                json=values.given(
                    nick=nick,
                    roles=values.snowflakes(roles),
                    communication_disabled_until=communication_disabled_until,
                    channel_id=values.snowflake(channel_id),
                    mute=mute,
                    deaf=deaf,
                    flags=flags,
                ),
                reason=reason,
            ),
            models.Member,
        )

    async def modify_current_member(
        self,
        guild_id: int,
        *,
        nick: values.Maybe[str | None] = msgspec.UNSET,
        avatar: values.Maybe[bytes | None] = msgspec.UNSET,
        banner: values.Maybe[bytes | None] = msgspec.UNSET,
        bio: values.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Member:
        """Changes how the bot looks in one server.

        Args:
            guild_id: The server.
            nick: Its name there. None removes it. Needs
                CHANGE_NICKNAME.
            avatar: The bytes of its picture there. None removes it.
            banner: The bytes of its banner there. None removes it.
            bio: What its profile says there. None removes it.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/members/@me",
                json=values.given(
                    nick=nick,
                    avatar=values.picture(avatar),
                    banner=values.picture(banner),
                    bio=bio,
                ),
                reason=reason,
            ),
            models.Member,
        )

    async def add_guild_member_role(
        self,
        guild_id: int,
        user_id: int,
        role_id: int,
        *,
        reason: str | None = None,
    ) -> None:
        """Gives a role to a member.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.
        """
        await self.request(
            "PUT",
            f"/guilds/{guild_id:d}/members/{user_id:d}/roles/{role_id:d}",
            reason=reason,
        )

    async def remove_guild_member_role(
        self,
        guild_id: int,
        user_id: int,
        role_id: int,
        *,
        reason: str | None = None,
    ) -> None:
        """Takes a role from a member.

        The role must be below the highest one of the bot.

        The bot needs the permission MANAGE_ROLES.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/members/{user_id:d}/roles/{role_id:d}",
            reason=reason,
        )

    async def remove_guild_member(
        self, guild_id: int, user_id: int, *, reason: str | None = None
    ) -> None:
        """Kicks someone out of a server.

        They can come back with an invite. `create_guild_ban` stops
        that.

        The bot needs the permission KICK_MEMBERS.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/members/{user_id:d}",
            reason=reason,
        )

    async def get_guild_join_requests(
        self,
        guild_id: int,
        *,
        status: values.Maybe[
            models.GuildJoinRequestApplicationStatus
        ] = msgspec.UNSET,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> models.GuildJoinRequestList:
        """Returns who asks to join a server.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            status: Only requests that are this far. Without it, those
                that wait for an answer.
            before: Only requests that are older than this ID.
            after: Only requests that are newer than this ID.
            limit: How many, up to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/requests",
                query=values.given(
                    status=status, before=before, after=after, limit=limit
                ),
            ),
            models.GuildJoinRequestList,
        )

    async def action_guild_join_request(
        self,
        guild_id: int,
        request_id: int,
        *,
        action: models.GuildJoinRequestApplicationStatus,
        rejection_reason: values.Maybe[str | None] = msgspec.UNSET,
    ) -> models.GuildJoinRequest:
        """Lets someone join a server, or refuses.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            request_id: The request.
            action: `APPROVED` or `REJECTED`.
            rejection_reason: Why not, up to 160 characters.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/requests/{request_id:d}",
                json=values.given(
                    action=action, rejection_reason=rejection_reason
                ),
            ),
            models.GuildJoinRequest,
        )
