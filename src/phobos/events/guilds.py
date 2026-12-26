"""Servers and the people in them."""

from phobos import models
from phobos.events import base


class GuildCreate(models.Guild, base.Event, frozen=True, kw_only=True):
    """A server is there: after connecting, joining or an outage."""

    member_count: int = 0
    members: tuple[models.Member, ...] = ()


class GuildUpdate(models.Guild, base.Event, frozen=True, kw_only=True):
    """A server changed."""


class GuildDelete(models.Model, base.Event, frozen=True, kw_only=True):
    """A server is gone, or Discord lost it for a while."""

    id: models.Snowflake
    unavailable: bool = False

    @property
    def is_outage(self) -> bool:
        """Whether the server will come back. The bot is still in it."""
        return self.unavailable


class MemberEvent(base.Event):
    """Someone joined or left a server."""

    __slots__ = ()

    guild_id: models.Snowflake
    user: models.User | None


class GuildMemberAdd(models.Member, MemberEvent, frozen=True, kw_only=True):
    """Someone joined a server."""

    guild_id: models.Snowflake


class GuildMemberRemove(models.Model, MemberEvent, frozen=True, kw_only=True):
    """Someone left a server, or was removed."""

    guild_id: models.Snowflake
    user: models.User | None = None
