"""Links that let people join."""

import datetime
import enum

from phobos.models.applications import applications
from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import links
from phobos.models.basics import snowflakes
from phobos.models.channels import channels
from phobos.models.guilds import guilds
from phobos.models.guilds import members as members_lib
from phobos.models.guilds import roles as roles_lib
from phobos.models.guilds import schedules
from phobos.models.users import users


class InviteType(enums.OpenEnum):
    """What someone gets who opens an invite."""

    GUILD = 0
    """A place in a server."""

    GROUP_DM = 1
    """A place in a group with direct messages."""

    FRIEND = 2
    """A new friend."""


class InviteTargetType(enums.OpenEnum):
    """What opens for someone who joins with an invite."""

    STREAM = 1
    """The screen that someone shares."""

    EMBEDDED_APPLICATION = 2
    """A game or another app inside Discord."""

    ROLE_SUBSCRIPTIONS_PURCHASE = 3


class GuildInviteFlags(enum.IntFlag):
    """Switches of an invite into a server."""

    IS_GUEST_INVITE = 1 << 0
    """People come only for one voice channel, not as members."""


class InviteStageInstance(base.Model, frozen=True, kw_only=True):
    """The talk that is live in the stage channel of an invite.

    Discord calls this old, and may stop sending it.
    """

    members: tuple[members_lib.Member, ...] = ()
    """The people who speak."""

    participant_count: int | None = None
    speaker_count: int | None = None
    topic: str = ""


class Invite(connected.Connected, base.Model, frozen=True, kw_only=True):
    """A link into a server or a group."""

    type: InviteType = InviteType.GUILD
    code: str = ""
    guild: guilds.Guild | None = None
    """Only what strangers may know, such as the name and the icon."""

    guild_id: snowflakes.Snowflake | None = None
    channel: channels.Channel | None = None
    """Only a few of its fields, such as the name and the type."""

    inviter: users.User | None = None
    target_type: InviteTargetType | None = None
    target_user: users.User | None = None
    """Whose stream opens."""

    target_application: applications.Application | None = None
    """The app that opens."""

    target_channel_id: snowflakes.Snowflake | None = None
    """Discord does not explain this one, nor `target_message_id`."""

    target_message_id: snowflakes.Snowflake | None = None
    approximate_member_count: int | None = None
    """About how many members there are. Only if you ask for counts."""

    approximate_presence_count: int | None = None
    """About how many of them are online. Only if you ask for counts."""

    expires_at: datetime.datetime | None = None
    """None means never."""

    guild_scheduled_event: schedules.GuildScheduledEvent | None = None
    """Only if you ask for it with the ID of the event."""

    stage_instance: InviteStageInstance | None = None
    flags: GuildInviteFlags = GuildInviteFlags(0)
    roles: tuple[roles_lib.Role, ...] | None = None
    """What people get when they join. Only the name, the position, the
    colors and the icon are real. Do not trust the other fields, above
    all not `permissions`.
    """

    uses: int | None = None
    """How often people used it. You find this and the next four fields
    in a list of invites, if the bot may manage the channel or the
    server. A single invite mostly comes without them.
    """

    max_uses: int | None = None
    """0 means no limit."""

    max_age: int | None = None
    """How many seconds it works after `created_at`. 0 means forever."""

    temporary: bool | None = None
    """Whether people are out again when they disconnect, unless they
    got a role.
    """

    created_at: datetime.datetime | None = None
    is_nickname_changeable: bool | None = None
    """Discord does not explain this one, nor `is_contact`."""

    is_contact: bool | None = None
    friends_count: int | None = None
    """Only in an invite of the type `FRIEND`."""

    def __post_init__(self) -> None:
        """Tells its parts the server that people join with it."""
        super().__post_init__()
        guild_id = connected.find_server(self)
        if guild_id is not None:
            connected.move(self, guild_id)

    @property
    def url(self) -> str:
        """The link to send to people."""
        return links.find_invite(self.code)

    async def delete(self, *, reason: str | None = None) -> "Invite":
        """Ends this invite. Nobody can join with it any more.

        The bot needs the permission MANAGE_CHANNELS in its channel, or
        MANAGE_GUILD.

        Args:
            reason: The text for the server's audit log.
        """
        return await self._client.delete_invite(self.code, reason=reason)


class InviteTargetUsersJobStatus(enums.OpenEnum):
    """How far Discord is with a list of people."""

    UNSPECIFIED = 0
    PROCESSING = 1
    COMPLETED = 2
    FAILED = 3
    """`InviteTargetUsersJob.error_message` says why."""


class InviteTargetUsersJob(base.Model, frozen=True, kw_only=True):
    """How far Discord is with the list of who may use an invite.

    It reads the list in the background, after it made the invite.
    """

    status: InviteTargetUsersJobStatus = InviteTargetUsersJobStatus.UNSPECIFIED
    total_users: int = 0
    processed_users: int = 0
    created_at: datetime.datetime | None = None
    completed_at: datetime.datetime | None = None
    """None until everyone is on the list."""

    error_message: str | None = None
