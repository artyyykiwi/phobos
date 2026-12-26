"""The start of a connection."""

from phobos import models
from phobos.events import base


class Ready(models.Model, base.Event, frozen=True, kw_only=True):
    """A new session has started."""

    user: models.User
    session_id: str
    resume_gateway_url: str | None = None
    guilds: tuple[models.Guild, ...] = ()
    """The bot's servers. Only their IDs are known at this moment."""


class Resumed(models.Model, base.Event, frozen=True, kw_only=True):
    """An old session continues, and nothing was missed."""
