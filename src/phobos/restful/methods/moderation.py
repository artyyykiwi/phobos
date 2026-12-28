"""The calls about bans and the audit log."""

from collections.abc import AsyncGenerator, Sequence
import datetime

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import values


class ModerationMethods(base.Caller):
    """The calls about bans and the audit log."""

    async def get_guild_bans(
        self,
        guild_id: int,
        *,
        before: models.Maybe[int] = msgspec.UNSET,
        after: models.Maybe[int] = msgspec.UNSET,
        limit: models.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Ban]:
        """Returns some bans of a server, by the ID of the person.

        The bot needs the permission BAN_MEMBERS or VIEW_AUDIT_LOG.
        `guild_bans` reads all of them.

        Args:
            guild_id: The server.
            before: Only people with a smaller ID than this one.
            after: Only people with a larger ID than this one. With
                `before`, this does nothing.
            limit: How many, up to 1,000, which is also the number
                without this.
        """
        return await self._ask(
            list[models.Ban],
            "GET",
            f"/guilds/{values.number(guild_id)}/bans",
            query=values.given(before=before, after=after, limit=limit),
        )

    def guild_bans(
        self, guild_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Ban]:
        """Reads all bans of a server, by the ID of the person.

        The bot needs the permission BAN_MEMBERS or VIEW_AUDIT_LOG.

        Args:
            guild_id: The server.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.get_guild_bans(
                guild_id, after=after, limit=limit
            ),
            lambda page: page,
            lambda ban: ban.user.id,
            size=1000,
            most=most,
            start=0,
        )

    async def get_guild_ban(self, guild_id: int, user_id: int) -> models.Ban:
        """Returns the ban of one person, with the reason.

        If the person has none, this raises `errors.NotFoundError`. The
        bot needs the permission BAN_MEMBERS or VIEW_AUDIT_LOG.
        """
        return await self._ask(
            models.Ban,
            "GET",
            f"/guilds/{values.number(guild_id)}/bans/{values.number(user_id)}",
        )

    async def create_guild_ban(
        self,
        guild_id: int,
        user_id: int,
        *,
        delete_message_seconds: models.Maybe[
            int | datetime.timedelta
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> None:
        """Bans someone, so that they cannot come back.

        It also works for people who are not in the server.

        The bot needs the permission BAN_MEMBERS.

        Args:
            guild_id: The server.
            user_id: The person.
            delete_message_seconds: Also delete what they wrote in this
                time before now. This is a `datetime.timedelta` or a
                number of seconds, up to 604,800, which is a week.
                Nobody can bring that back.
            reason: The text for the server's audit log.
        """
        await self.request(
            "PUT",
            f"/guilds/{values.number(guild_id)}/bans/{values.number(user_id)}",
            json=values.given(
                delete_message_seconds=values.seconds(delete_message_seconds)
            ),
            reason=reason,
        )

    async def remove_guild_ban(
        self, guild_id: int, user_id: int, *, reason: str | None = None
    ) -> None:
        """Ends a ban, so that the person can join again.

        It does not bring them back. They need an invite.

        The bot needs the permission BAN_MEMBERS.
        """
        await self.request(
            "DELETE",
            f"/guilds/{values.number(guild_id)}/bans/{values.number(user_id)}",
            reason=reason,
        )

    async def bulk_guild_ban(
        self,
        guild_id: int,
        *,
        user_ids: Sequence[int],
        delete_message_seconds: models.Maybe[
            int | datetime.timedelta
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.BulkBan:
        """Bans up to 200 people at once.

        The answer says who has a ban now, and for whom it failed. Those
        who had a ban before count as failed. If it failed for everyone,
        this raises.

        The bot needs the permissions BAN_MEMBERS and MANAGE_GUILD.

        Args:
            guild_id: The server.
            user_ids: The people, up to 200.
            delete_message_seconds: Also delete what they wrote in this
                time before now. This is a `datetime.timedelta` or a
                number of seconds, up to 604,800, which is a week.
                Nobody can bring that back.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.BulkBan,
            "POST",
            f"/guilds/{values.number(guild_id)}/bulk-ban",
            json=values.given(
                user_ids=values.snowflakes(user_ids),
                delete_message_seconds=values.seconds(delete_message_seconds),
            ),
            reason=reason,
        )

    async def get_guild_prune_count(
        self,
        guild_id: int,
        *,
        days: models.Maybe[int] = msgspec.UNSET,
        include_roles: models.Maybe[Sequence[int]] = msgspec.UNSET,
    ) -> models.GuildPrune:
        """Counts who `begin_guild_prune` would kick now.

        Some servers want ADMINISTRATOR for this.

        The bot needs the permissions MANAGE_GUILD and KICK_MEMBERS.

        Args:
            guild_id: The server.
            days: For how many days somebody was away, up to 30. It is 7
                without this.
            include_roles: Count people with these roles too. Without
                this, only people without any role.
        """
        return await self._ask(
            models.GuildPrune,
            "GET",
            f"/guilds/{values.number(guild_id)}/prune",
            query=values.given(
                days=days, include_roles=values.commas(include_roles)
            ),
        )

    async def begin_guild_prune(
        self,
        guild_id: int,
        *,
        days: models.Maybe[int] = msgspec.UNSET,
        include_roles: models.Maybe[Sequence[int]] = msgspec.UNSET,
        compute_prune_count: models.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.GuildPrune:
        """Kicks everyone who was away for some days.

        Nobody can undo it, so call `get_guild_prune_count` first. Some
        servers want ADMINISTRATOR for this.

        The bot needs the permissions MANAGE_GUILD and KICK_MEMBERS.

        Args:
            guild_id: The server.
            days: For how many days somebody was away, up to 30. It is 7
                without this.
            include_roles: Kick people with these roles too. Without
                this, only people without any role.
            compute_prune_count: Whether the answer has the number of
                people. Say False in a large server.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.GuildPrune,
            "POST",
            f"/guilds/{values.number(guild_id)}/prune",
            json=values.given(
                days=days,
                include_roles=values.snowflakes(include_roles),
                compute_prune_count=compute_prune_count,
            ),
            reason=reason,
        )

    async def modify_guild_incident_actions(
        self,
        guild_id: int,
        *,
        invites_disabled_until: models.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        dms_disabled_until: models.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
    ) -> models.IncidentsData:
        """Stops invites or direct messages in a server for a while.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            invites_disabled_until: Until then nobody can join, for 24
                hours at most. None ends it now.
            dms_disabled_until: Until then members cannot write to each
                other outside the server, for 24 hours at most. None
                ends it now.
        """
        return await self._ask(
            models.IncidentsData,
            "PUT",
            f"/guilds/{values.number(guild_id)}/incident-actions",
            json=values.given(
                invites_disabled_until=invites_disabled_until,
                dms_disabled_until=dms_disabled_until,
            ),
        )

    async def get_guild_audit_log(
        self,
        guild_id: int,
        *,
        user_id: models.Maybe[int] = msgspec.UNSET,
        target_id: models.Maybe[int] = msgspec.UNSET,
        action_type: models.Maybe[models.AuditLogEvent] = msgspec.UNSET,
        before: models.Maybe[int] = msgspec.UNSET,
        after: models.Maybe[int] = msgspec.UNSET,
        limit: models.Maybe[int] = msgspec.UNSET,
    ) -> models.AuditLog:
        """Returns who changed what in a server, the newest first.

        It also has the people, the webhooks and more that the entries
        are about. `guild_audit_log` reads all entries.

        The bot needs the permission VIEW_AUDIT_LOG.

        Args:
            guild_id: The server.
            user_id: Only what this person did.
            target_id: Only what happened to this person, channel or
                other thing.
            action_type: Only one kind of change.
            before: Only entries that are older than this ID.
            after: Only entries that are newer than this ID. Then the
                oldest comes first.
            limit: How many, up to 100. It is 50 without this.
        """
        return await self._ask(
            models.AuditLog,
            "GET",
            f"/guilds/{values.number(guild_id)}/audit-logs",
            query=values.given(
                user_id=user_id,
                target_id=target_id,
                action_type=action_type,
                before=before,
                after=after,
                limit=limit,
            ),
        )

    def guild_audit_log(
        self,
        guild_id: int,
        *,
        user_id: models.Maybe[int] = msgspec.UNSET,
        target_id: models.Maybe[int] = msgspec.UNSET,
        action_type: models.Maybe[models.AuditLogEvent] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[models.AuditLogEntry]:
        """Reads who changed what in a server, the newest first.

        The bot needs the permission VIEW_AUDIT_LOG.

        Args:
            guild_id: The server.
            user_id: Only what this person did.
            target_id: Only what happened to this person, channel or
                other thing.
            action_type: Only one kind of change.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda before, limit: self.get_guild_audit_log(
                guild_id,
                user_id=user_id,
                target_id=target_id,
                action_type=action_type,
                before=before,
                limit=limit,
            ),
            lambda page: page.audit_log_entries,
            lambda entry: entry.id,
            size=100,
            most=most,
        )
