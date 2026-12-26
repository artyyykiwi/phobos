"""People who had to leave a server."""

from phobos.models.basics import base
from phobos.models.basics import snowflakes
from phobos.models.users import users


class Ban(base.Model, frozen=True, kw_only=True):
    """Someone who cannot come back to a server."""

    user: users.User
    reason: str | None = None


class BulkBan(base.Model, frozen=True, kw_only=True):
    """What happened when a bot banned many people at once."""

    banned_users: tuple[snowflakes.Snowflake, ...] = ()
    failed_users: tuple[snowflakes.Snowflake, ...] = ()
    """Nothing changed for these. Some may have had a ban before."""


class GuildPrune(base.Model, frozen=True, kw_only=True):
    """How many inactive people a server removed, or would remove."""

    pruned: int | None = None
    """None when the bot asked Discord not to count them."""
