"""Limits and addresses of the gateway."""

from phobos.models.basics import base
from phobos.models.basics import snowflakes


class SessionStartLimit(base.Model, frozen=True, kw_only=True):
    """How many new connections a bot may open.

    To continue a lost connection does not count. All shards share the
    numbers.
    """

    total: int | None = None
    """How many Discord allows in a day."""

    remaining: int | None = None
    reset_after: int | None = None
    """Milliseconds until `remaining` is `total` again."""

    max_concurrency: int = 1
    """How many shards may start within 5 seconds."""


class GatewayInformation(base.Model, frozen=True, kw_only=True):
    """Where and how to connect.

    Without a token, Discord tells only the address.
    """

    url: str
    shards: int | None = None
    """How many connections Discord recommends for this bot."""

    session_start_limit: SessionStartLimit | None = None


class RateLimitMetadata(base.Model, frozen=True, kw_only=True):
    """Which request came too early.

    Discord describes only the request for members. For a new kind of
    request, both fields may be None.
    """

    guild_id: snowflakes.Snowflake | None = None
    nonce: str | None = None
    """The text that you sent with the request."""
