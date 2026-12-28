"""Voice channels, and the people in them."""

import datetime

from phobos import models
from phobos.events import base


class VoiceStateUpdate(
    models.VoiceState, base.Event, frozen=True, kw_only=True, weakref=True
):
    """Someone joined, left or moved, or turned something on or off.

    `channel_id` is None when the person left. It needs the intent
    `GUILD_VOICE_STATES`.
    """


class VoiceServerUpdate(models.Model, base.Event, frozen=True, kw_only=True):
    """Where to connect for voice."""

    guild_id: models.Snowflake
    token: models.Secret
    endpoint: str | None = None
    """None while Discord looks for a server. More events follow."""


class VoiceChannelEffectSend(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Someone plays a sound or shows an emoji in a voice channel.

    It comes only for the channel that the bot is in, and it needs the
    intent `GUILD_VOICE_STATES`.
    """

    guild_id: models.Snowflake
    channel_id: models.Snowflake
    user_id: models.Snowflake
    emoji: models.Emoji | None = None
    """What flies over the screen. A sound can have one too."""

    animation_type: models.AnimationType | None = None
    animation_id: int | None = None
    """How the emoji moves. Discord does not list the numbers."""

    sound_id: models.Snowflake | None = None
    """None if it is only an emoji."""

    sound_volume: float | None = None
    """From 0 to 1."""


class VoiceChannelStatusUpdate(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """The text below the name of a voice channel changed.

    It needs the intent `GUILDS`.
    """

    id: models.Snowflake
    """The channel."""

    guild_id: models.Snowflake
    status: str | None = None
    """None if there is no text now."""


class VoiceChannelStartTimeUpdate(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """A call in a voice channel began or ended.

    It needs the intent `GUILDS`.
    """

    id: models.Snowflake
    """The channel."""

    guild_id: models.Snowflake
    voice_start_time: int | None = None
    """In seconds since 1970. None if there is no call now."""

    @property
    def started_at(self) -> datetime.datetime | None:
        """The same moment as a date."""
        if self.voice_start_time is None:
            return None
        return datetime.datetime.fromtimestamp(
            self.voice_start_time, datetime.UTC
        )


class ChannelInfo(models.Model, base.Event, frozen=True, kw_only=True):
    """What voice channels show, because the bot asked for it.

    `request_channel_info` of a gateway does that. Later changes come as
    `VoiceChannelStatusUpdate` and `VoiceChannelStartTimeUpdate`.
    """

    guild_id: models.Snowflake
    channels: tuple[models.VoiceChannelInfo, ...] = ()
