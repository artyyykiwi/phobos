"""People in voice channels, and where Discord's voice servers are."""

import datetime

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.guilds import members


class VoiceState(base.Model, frozen=True, kw_only=True):
    """Where someone is, and whether they can hear and speak."""

    user_id: snowflakes.Snowflake
    guild_id: snowflakes.Snowflake | None = None
    """None in the list that comes with a server."""

    channel_id: snowflakes.Snowflake | None = None
    """None when the person left."""

    member: members.Member | None = None
    session_id: str = ""
    """A voice server asks for it when the bot connects."""

    deaf: bool = False
    """Whether moderators stopped them from hearing others."""

    mute: bool = False
    """Whether moderators stopped them from speaking."""

    self_deaf: bool = False
    """Whether they turned off the sound themselves."""

    self_mute: bool = False
    """Whether they turned off their microphone themselves."""

    self_stream: bool | None = None
    """Whether they share their screen. None means no as well."""

    self_video: bool = False
    """Whether their camera is on."""

    suppress: bool = False
    """Whether they lack the right to speak, like a stage audience."""

    request_to_speak_timestamp: datetime.datetime | None = None
    """When they raised their hand on a stage."""

    @property
    def is_deafened(self) -> bool:
        """Whether they hear nobody, whoever turned the sound off."""
        return self.deaf or self.self_deaf

    @property
    def is_muted(self) -> bool:
        """Whether nobody can hear them, for whatever reason."""
        return self.mute or self.self_mute or self.suppress


class VoiceRegion(base.Model, frozen=True, kw_only=True):
    """A place in the world where Discord has voice servers."""

    id: str
    """Text such as `rotterdam`, not a number."""

    name: str = ""
    optimal: bool = False
    """Whether it is the closest one to the bot."""

    deprecated: bool = False
    """Whether it goes away. Do not choose it for a channel."""

    custom: bool = False
    """Whether it was made for something special, such as an event."""


class AnimationType(enums.OpenEnum):
    """How an emoji flies over a voice channel."""

    PREMIUM = 0
    """A special one, for people with Nitro."""

    BASIC = 1


class VoiceChannelInfo(base.Model, frozen=True, kw_only=True):
    """What people see at a voice channel in the list of channels."""

    id: snowflakes.Snowflake
    """The channel."""

    status: str | None = None
    """A short text about what goes on there."""

    voice_start_time: int | None = None
    """When the call began, in seconds since 1970. None without one."""

    @property
    def started_at(self) -> datetime.datetime | None:
        """The same moment as a date."""
        if self.voice_start_time is None:
            return None
        return datetime.datetime.fromtimestamp(
            self.voice_start_time, datetime.UTC
        )
