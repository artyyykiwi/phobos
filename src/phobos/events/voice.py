"""What a voice connection needs to start."""

from phobos import models
from phobos.events import base


class VoiceStateUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone joined, left or moved between voice channels."""

    user_id: models.Snowflake
    session_id: str
    guild_id: models.Snowflake | None = None
    channel_id: models.Snowflake | None = None
    """Missing when the person left."""


class VoiceServerUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """Where to connect for voice."""

    guild_id: models.Snowflake
    token: models.Secret
    endpoint: str | None = None
    """Missing while Discord looks for a server. More events follow."""
