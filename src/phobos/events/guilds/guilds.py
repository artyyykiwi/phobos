"""Servers, their roles and the people in them."""

import datetime

from phobos import models
from phobos.events import base


class GuildCreate(models.Guild, base.Event, frozen=True, kw_only=True):
    """A server is there: after connecting, joining or an outage."""

    is_new: bool = False
    """Whether somebody has just added the bot, so it can say hello.

    A gateway of Phobos finds this out, because Discord does not say it.
    A server that came while the bot was offline is not new.
    """

    joined_at: datetime.datetime | None = None
    """When the bot joined."""

    large: bool | None = None
    """Whether it has so many people that Discord leaves out those who
    are offline.
    """

    member_count: int | None = None
    """How many people are in it, online or not. None in an outage."""

    members: tuple[models.Member, ...] = ()
    """Without the intent `GUILD_PRESENCES`, or with more than 75,000
    people, only the bot and those who are in a voice channel.
    """

    presences: tuple[models.Presence, ...] = ()
    """Who is online, and what they do. Discord leaves out the same
    people as in `members`.
    """

    threads: tuple[models.Channel, ...] = ()
    """The threads that the bot may see and that are not archived."""

    voice_states: tuple[models.VoiceState, ...] = ()
    """Who is in a voice channel. `guild_id` is None in them."""

    stage_instances: tuple[models.StageInstance, ...] = ()
    guild_scheduled_events: tuple[models.GuildScheduledEvent, ...] = ()
    soundboard_sounds: tuple[models.SoundboardSound, ...] = ()


class GuildUpdate(
    models.Guild, base.Event, frozen=True, kw_only=True, weakref=True
):
    """A server changed."""


class GuildDelete(
    models.Model, base.Event, frozen=True, kw_only=True, weakref=True
):
    """A server is gone, or Discord lost it for a while."""

    id: models.Snowflake
    unavailable: bool = False

    @property
    def is_outage(self) -> bool:
        """Whether the server will come back. The bot is still in it."""
        return self.unavailable


class RoleEvent(base.Event):
    """Something happened to one role."""

    __slots__ = ()

    guild_id: models.Snowflake


class GuildRoleCreate(models.Model, RoleEvent, frozen=True, kw_only=True):
    """A role is new."""

    guild_id: models.Snowflake
    role: models.Role


class GuildRoleUpdate(
    models.Model, RoleEvent, frozen=True, kw_only=True, weakref=True
):
    """A role changed."""

    guild_id: models.Snowflake
    role: models.Role


class GuildRoleDelete(
    models.Model, RoleEvent, frozen=True, kw_only=True, weakref=True
):
    """A role is gone. Only its ID is left."""

    guild_id: models.Snowflake
    role_id: models.Snowflake


class MemberEvent(base.Event):
    """Someone joined or left a server, or changed in it.

    These events need the privileged intent `GUILD_MEMBERS`.
    """

    __slots__ = ()

    guild_id: models.Snowflake
    user: models.User | None


class GuildMemberAdd(models.Member, MemberEvent, frozen=True, kw_only=True):
    """Someone joined a server.

    Discord may also send it for someone who is in the server already.
    It needs the privileged intent `GUILD_MEMBERS`.
    """

    guild_id: models.Snowflake


class GuildMemberUpdate(
    models.Member, MemberEvent, frozen=True, kw_only=True, weakref=True
):
    """Someone has other roles, another nickname or another name.

    It needs the privileged intent `GUILD_MEMBERS`. Without it, only the
    changes of the bot itself come.
    """

    guild_id: models.Snowflake


class GuildMemberRemove(
    models.Model, MemberEvent, frozen=True, kw_only=True, weakref=True
):
    """Someone left a server, or was removed.

    It needs the privileged intent `GUILD_MEMBERS`.
    """

    guild_id: models.Snowflake
    user: models.User | None = None


class GuildMembersChunk(models.Model, base.Event, frozen=True, kw_only=True):
    """Some members of a server, because the bot asked for them.

    `request_guild_members` of a gateway does that. The answer comes in
    one event or in several, with up to 1,000 people in each. When
    `is_last` is true, you have them all.
    """

    guild_id: models.Snowflake
    members: tuple[models.Member, ...] = ()
    chunk_index: int
    """The number of this part, from 0 on."""

    chunk_count: int
    """How many parts the whole answer has."""

    not_found: tuple[models.Snowflake, ...] = ()
    """The IDs that you asked for and that belong to nobody here."""

    presences: tuple[models.Presence, ...] = ()
    """What these people do. Only if you asked for that."""

    nonce: str | None = None
    """The text that you sent with the request. It tells apart the
    answers to several requests.
    """

    @property
    def is_last(self) -> bool:
        """Whether this is the end of the answer."""
        return self.chunk_index + 1 == self.chunk_count
