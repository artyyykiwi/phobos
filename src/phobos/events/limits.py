"""What the gateway did not accept."""

import msgspec

from phobos import models
from phobos.events import base


class RateLimited(models.Model, base.Event, frozen=True, kw_only=True):
    """Discord ignored a request, because it came too early.

    So far, only one request has a limit of its own: all members of a
    server, once in 30 seconds.
    """

    opcode: int
    """Which request it was. 8 is `request_guild_members`."""

    retry_after: float
    """How many seconds to wait before you ask again."""

    metadata: models.RateLimitMetadata | None = msgspec.field(
        default=None, name="meta"
    )
    """What you asked for."""
