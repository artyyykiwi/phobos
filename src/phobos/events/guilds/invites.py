"""Links that let people join."""

import datetime

from phobos import models
from phobos.events import base


class InviteEvent(base.Event):
    """Something happened to one invite.

    These events need the intent `GUILD_INVITES`, and the bot needs the
    permission `MANAGE_CHANNELS` in that channel.
    """

    __slots__ = ()

    code: str
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None


class InviteCreate(models.Model, InviteEvent, frozen=True, kw_only=True):
    """Someone made an invite.

    This is less than a `models.Invite` tells. When people use the
    invite, no event says so.
    """

    code: str
    """The end of the link."""

    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
    inviter: models.User | None = None
    created_at: datetime.datetime | None = None
    max_age: int | None = None
    """How many seconds it works. 0 means forever."""

    expires_at: datetime.datetime | None = None
    """None means never."""

    max_uses: int | None = None
    """0 means no limit."""

    uses: int = 0
    """Always 0, because it is new."""

    temporary: bool = False
    """Whether people are out again when they disconnect, unless they
    got a role.
    """

    role_ids: tuple[models.Snowflake, ...] = ()
    """What people get when they join."""

    target_type: models.InviteTargetType | None = None
    """What opens for people in the voice channel."""

    target_user: models.User | None = None
    """Whose stream opens."""

    target_application: models.Application | None = None
    """The app that opens. Discord sends only a part of it."""


class InviteDelete(models.Model, InviteEvent, frozen=True, kw_only=True):
    """Someone deleted an invite."""

    code: str
    channel_id: models.Snowflake
    guild_id: models.Snowflake | None = None
