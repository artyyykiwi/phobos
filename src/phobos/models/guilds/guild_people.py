"""What a bot can do with the people of a server."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import member_actions

if TYPE_CHECKING:
    from phobos.models.guilds import members as members_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.moderation import bans
    from phobos.models.sending import inputs
    from phobos.models.users import users as users_lib


class GuildPeopleActions(connected.Server):
    """The methods of a server about its people."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def fetch_member(
        self, user: users_lib.User | members_lib.Member | int
    ) -> members_lib.Member:
        """Returns a member of this server.

        If the person is not there, this raises `errors.NotFoundError`.

        Args:
            user: The person, or their ID.
        """
        return await self._client.get_guild_member(
            self.id, member_actions.find_user_id(user)
        )

    def fetch_members(
        self, *, most: int | None = None
    ) -> AsyncGenerator[members_lib.Member]:
        """Reads all members of this server, by their ID.

        The app needs the Server Members Intent for this.

        Args:
            most: How many to read. Without it, all of them.
        """
        return self._client.guild_members(self.id, most=most)

    async def search_members(
        self, query: str, *, limit: inputs.Maybe[int] = msgspec.UNSET
    ) -> list[members_lib.Member]:
        """Finds members by the first letters of their name.

        Args:
            query: How the name of the person or their nickname starts.
            limit: How many, up to 1,000. It is only 1 without this.
        """
        return await self._client.search_guild_members(
            self.id, query=query, limit=limit
        )

    async def edit_me(
        self,
        *,
        nick: inputs.Maybe[str | None] = msgspec.UNSET,
        avatar: inputs.Maybe[bytes | None] = msgspec.UNSET,
        banner: inputs.Maybe[bytes | None] = msgspec.UNSET,
        bio: inputs.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> members_lib.Member:
        """Changes how the bot looks in this server.

        Args:
            nick: Its name here. None removes it. Needs CHANGE_NICKNAME.
            avatar: The bytes of its picture here. None removes it.
            banner: The bytes of its banner here. None removes it.
            bio: What its profile says here. None removes it.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_current_member(
            self.id,
            nick=nick,
            avatar=avatar,
            banner=banner,
            bio=bio,
            reason=reason,
        )

    async def kick(
        self,
        user: users_lib.User | members_lib.Member | int,
        *,
        reason: str | None = None,
    ) -> None:
        """Kicks someone out of this server.

        They can come back with an invite. `ban` stops that.

        The bot needs the permission KICK_MEMBERS.

        Args:
            user: The person, or their ID.
            reason: The text for the server's audit log.
        """
        await self._client.remove_guild_member(
            self.id, member_actions.find_user_id(user), reason=reason
        )

    async def ban(
        self,
        user: users_lib.User | members_lib.Member | int,
        *,
        delete_message_seconds: inputs.Maybe[
            int | datetime.timedelta
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Bans someone, so that they cannot come back.

        It also works for people who are not in the server.

        The bot needs the permission BAN_MEMBERS.

        Args:
            user: The person, or their ID.
            delete_message_seconds: Also delete what they wrote in this
                time before now. This is a `datetime.timedelta` or a
                number of seconds, up to 604,800, which is a week.
                Nobody can bring that back.
            reason: The text for the server's audit log.
        """
        await self._client.create_guild_ban(
            self.id,
            member_actions.find_user_id(user),
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def bulk_ban(
        self,
        users: Sequence[users_lib.User | members_lib.Member | int],
        *,
        delete_message_seconds: inputs.Maybe[
            int | datetime.timedelta
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> bans.BulkBan:
        """Bans up to 200 people at once.

        The answer says who has a ban now, and for whom it failed. Those
        who had a ban before count as failed. If it failed for everyone,
        this raises.

        The bot needs the permissions BAN_MEMBERS and MANAGE_GUILD.

        Args:
            users: The people, or their IDs. Up to 200.
            delete_message_seconds: Also delete what they wrote in this
                time before now. This is a `datetime.timedelta` or a
                number of seconds, up to 604,800, which is a week.
                Nobody can bring that back.
            reason: The text for the server's audit log.
        """
        return await self._client.bulk_guild_ban(
            self.id,
            user_ids=[member_actions.find_user_id(user) for user in users],
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def unban(
        self,
        user: users_lib.User | members_lib.Member | int,
        *,
        reason: str | None = None,
    ) -> None:
        """Ends a ban, so that the person can join again.

        It does not bring them back. They need an invite.

        The bot needs the permission BAN_MEMBERS.

        Args:
            user: The person, or their ID.
            reason: The text for the server's audit log.
        """
        await self._client.remove_guild_ban(
            self.id, member_actions.find_user_id(user), reason=reason
        )

    async def fetch_ban(
        self, user: users_lib.User | members_lib.Member | int
    ) -> bans.Ban:
        """Returns the ban of one person, with the reason.

        If the person has none, this raises `errors.NotFoundError`. The
        bot needs the permission BAN_MEMBERS or VIEW_AUDIT_LOG.

        Args:
            user: The person, or their ID.
        """
        return await self._client.get_guild_ban(
            self.id, member_actions.find_user_id(user)
        )

    def fetch_bans(
        self, *, most: int | None = None
    ) -> AsyncGenerator[bans.Ban]:
        """Reads all bans of this server, by the ID of the person.

        The bot needs the permission BAN_MEMBERS or VIEW_AUDIT_LOG.

        Args:
            most: How many to read. Without it, all of them.
        """
        return self._client.guild_bans(self.id, most=most)

    async def prune(
        self,
        *,
        days: inputs.Maybe[int] = msgspec.UNSET,
        include_roles: inputs.Maybe[
            Sequence[roles_lib.Role | int]
        ] = msgspec.UNSET,
        compute_prune_count: inputs.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> bans.GuildPrune:
        """Kicks everyone who was away for some days.

        Nobody can undo it, so call `fetch_prune_count` first. Some
        servers want ADMINISTRATOR for this.

        The bot needs the permissions MANAGE_GUILD and KICK_MEMBERS.

        Args:
            days: For how many days somebody was away, up to 30. It is 7
                without this.
            include_roles: Kick people with these roles too. Without
                this, only people without any role.
            compute_prune_count: Whether the answer has the number of
                people. Say False in a large server.
            reason: The text for the server's audit log.
        """
        return await self._client.begin_guild_prune(
            self.id,
            days=days,
            include_roles=unique.find_ids(include_roles),
            compute_prune_count=compute_prune_count,
            reason=reason,
        )

    async def fetch_prune_count(
        self,
        *,
        days: inputs.Maybe[int] = msgspec.UNSET,
        include_roles: inputs.Maybe[
            Sequence[roles_lib.Role | int]
        ] = msgspec.UNSET,
    ) -> bans.GuildPrune:
        """Counts who `prune` would kick now.

        Some servers want ADMINISTRATOR for this.

        The bot needs the permissions MANAGE_GUILD and KICK_MEMBERS.

        Args:
            days: For how many days somebody was away, up to 30. It is 7
                without this.
            include_roles: Count people with these roles too. Without
                this, only people without any role.
        """
        return await self._client.get_guild_prune_count(
            self.id, days=days, include_roles=unique.find_ids(include_roles)
        )
