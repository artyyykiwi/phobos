"""What a voice connection needs to start."""

from phobos import models
from phobos.events import base


class VoiceStateUpdate(
    models.VoiceState, base.Event, frozen=True, kw_only=True
):
    """Someone joined, left or moved, or turned something on or off.

    `channel_id` is None when the person left.
    """


class VoiceServerUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """Where to connect for voice."""

    guild_id: models.Snowflake
    token: models.Secret
    endpoint: str | None = None
    """None while Discord looks for a server. More events follow."""
