"""The start of a connection."""

import msgspec

from phobos import models
from phobos.events import base


class Ready(models.Model, base.Event, frozen=True, kw_only=True):
    """A new session has started."""

    user: models.User
    session_id: str
    resume_gateway_url: str | None = None
    guilds: tuple[models.Guild, ...] = ()
    """The bot's servers. Only their IDs are known at this moment."""

    version: int | None = msgspec.field(default=None, name="v")
    """The version of the gateway."""

    shard: tuple[int, int] | None = None
    """The number of this connection, and how many there are. With it,
    `guilds` has only the servers of this one.
    """

    application: models.Application | None = None
    """The bot's app. Only its ID and its flags."""


class Resumed(models.Model, base.Event, frozen=True, kw_only=True):
    """An old session continues, and nothing was missed."""
