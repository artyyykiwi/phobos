"""The calls about invites, and who may use them."""

from collections.abc import Sequence

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import base
from phobos.restful import values


class InviteMethods(base.Caller):
    """The calls about invites, and who may use them."""

    async def get_invite(
        self,
        invite_code: str,
        *,
        with_counts: values.Maybe[bool] = msgspec.UNSET,
        guild_scheduled_event_id: values.Maybe[int] = msgspec.UNSET,
    ) -> models.Invite:
        """Returns an invite, also one of another server.

        Args:
            invite_code: The end of the link, such as `phobos`.
            with_counts: Whether to tell about how many members there
                are.
            guild_scheduled_event_id: A planned event to show with the
                invite.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/invites/{values.part(invite_code)}",
                query=values.given(
                    with_counts=with_counts,
                    guild_scheduled_event_id=guild_scheduled_event_id,
                ),
            ),
            models.Invite,
        )

    async def delete_invite(
        self, invite_code: str, *, reason: str | None = None
    ) -> models.Invite:
        """Deletes an invite, so that nobody can use it any more.

        The bot needs the permission MANAGE_CHANNELS in the channel of
        the invite, or MANAGE_GUILD.
        """
        return models.decode(
            await self.request(
                "DELETE", f"/invites/{values.part(invite_code)}", reason=reason
            ),
            models.Invite,
        )

    async def get_guild_invites(self, guild_id: int) -> list[models.Invite]:
        """Returns all invites of a server.

        The bot needs the permission MANAGE_GUILD or VIEW_AUDIT_LOG.
        Only with the first one it learns how often each was used.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/invites"),
            list[models.Invite],
        )

    async def get_channel_invites(
        self, channel_id: int
    ) -> list[models.Invite]:
        """Returns all invites to a channel of a server.

        The bot needs the permission MANAGE_CHANNELS.
        """
        return models.decode(
            await self.request("GET", f"/channels/{channel_id:d}/invites"),
            list[models.Invite],
        )

    async def create_channel_invite(
        self,
        channel_id: int,
        *,
        max_age: values.Maybe[int] = msgspec.UNSET,
        max_uses: values.Maybe[int] = msgspec.UNSET,
        temporary: values.Maybe[bool] = msgspec.UNSET,
        unique: values.Maybe[bool] = msgspec.UNSET,
        target_type: values.Maybe[models.InviteTargetType] = msgspec.UNSET,
        target_user_id: values.Maybe[int] = msgspec.UNSET,
        target_application_id: values.Maybe[int] = msgspec.UNSET,
        target_user_ids: values.Maybe[Sequence[int]] = msgspec.UNSET,
        target_users_file: values.Maybe[layouts.File] = msgspec.UNSET,
        role_ids: values.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Invite:
        """Makes an invite to a channel of a server.

        Discord may return an old invite with the same settings, unless
        you ask for a `unique` one.

        The bot needs the permission CREATE_INSTANT_INVITE.

        Args:
            channel_id: The channel.
            max_age: How many seconds it works, up to 604,800. 0 is
                forever, and it is one day without this.
            max_uses: How many people can use it, up to 100. 0 means no
                limit.
            temporary: Whether people leave the server again when they
                go offline without a role.
            unique: Whether to make a new one in any case.
            target_type: What people see when they join a call with it.
            target_user_id: Whose stream to open, for `STREAM`.
            target_application_id: Which activity to open, for
                `EMBEDDED_APPLICATION`.
            target_user_ids: Only these people can use it, up to 1,000.
            target_users_file: The same for more people: a CSV file with
                one ID on each line. Give only one of the two.
            role_ids: Roles that people get with it. The bot needs
                MANAGE_ROLES for that.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/channels/{channel_id:d}/invites",
                json=values.given(
                    max_age=max_age,
                    max_uses=max_uses,
                    temporary=temporary,
                    unique=unique,
                    target_type=target_type,
                    target_user_id=values.snowflake(target_user_id),
                    target_application_id=values.snowflake(
                        target_application_id
                    ),
                    target_user_ids=values.snowflakes(target_user_ids),
                    role_ids=values.snowflakes(role_ids),
                ),
                files=values.given(target_users_file=target_users_file),
                reason=reason,
            ),
            models.Invite,
        )

    async def get_invite_target_users(self, invite_code: str) -> bytes:
        """Returns who can use an invite, as a CSV file.

        The first line is `user_id`, and then comes one ID on each line.
        The bot must have made the invite, or needs the permission
        MANAGE_GUILD or VIEW_AUDIT_LOG.
        """
        return await self.request(
            "GET", f"/invites/{values.part(invite_code)}/target-users"
        )

    async def update_invite_target_users(
        self, invite_code: str, *, target_users_file: layouts.File
    ) -> None:
        """Sets who can use an invite, from a CSV file.

        It replaces the old list. Discord needs a while for a long one,
        and `get_invite_target_users_job_status` tells how far it is.
        The bot must have made the invite, or needs the permission
        MANAGE_GUILD.

        Args:
            invite_code: The end of the link, such as `phobos`.
            target_users_file: One ID on each line. A wrong ID makes the
                whole call fail.
        """
        await self.request(
            "PUT",
            f"/invites/{values.part(invite_code)}/target-users",
            files=values.given(target_users_file=target_users_file),
        )

    async def get_invite_target_users_job_status(
        self, invite_code: str
    ) -> models.InviteTargetUsersJob:
        """Returns how far Discord is with the list of an invite.

        The bot must have made the invite, or needs the permission
        MANAGE_GUILD or VIEW_AUDIT_LOG.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/invites/{values.part(invite_code)}/target-users/job-status",
            ),
            models.InviteTargetUsersJob,
        )

    async def add_invite_target_user(
        self, invite_code: str, user_id: int
    ) -> None:
        """Lets one more person use an invite.

        The bot must have made the invite, or needs the permission
        MANAGE_GUILD.
        """
        await self.request(
            "PUT",
            f"/invites/{values.part(invite_code)}/target-users/{user_id:d}",
        )

    async def remove_invite_target_user(
        self, invite_code: str, user_id: int
    ) -> None:
        """Takes a person off the list of an invite.

        The bot must have made the invite, or needs the permission
        MANAGE_GUILD.
        """
        await self.request(
            "DELETE",
            f"/invites/{values.part(invite_code)}/target-users/{user_id:d}",
        )

    async def bulk_add_invite_target_users(
        self, invite_code: str, *, user_ids: Sequence[int]
    ) -> None:
        """Lets many more people use an invite.

        The bot must have made the invite, or needs the permission
        MANAGE_GUILD.

        Args:
            invite_code: The end of the link, such as `phobos`.
            user_ids: The people, up to 1,000.
        """
        await self.request(
            "POST",
            f"/invites/{values.part(invite_code)}/target-users/bulk-add",
            json=values.given(user_ids=values.snowflakes(user_ids)),
        )

    async def bulk_delete_invite_target_users(
        self, invite_code: str, *, user_ids: Sequence[int]
    ) -> None:
        """Takes many people off the list of an invite.

        The bot must have made the invite, or needs the permission
        MANAGE_GUILD.

        Args:
            invite_code: The end of the link, such as `phobos`.
            user_ids: The people, up to 1,000.
        """
        await self.request(
            "POST",
            f"/invites/{values.part(invite_code)}/target-users/bulk-delete",
            json=values.given(user_ids=values.snowflakes(user_ids)),
        )
