"""Talks on a stage."""

from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import stage_actions


class StageInstancePrivacyLevel(enums.OpenEnum):
    """Who can find a talk."""

    PUBLIC = 1
    """Old. Everyone, also outside the server."""

    GUILD_ONLY = 2
    """Only people in the server."""


class StageInstance(
    stage_actions.StageInstanceActions,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """A talk that is live in a stage channel."""

    guild_id: snowflakes.Snowflake | None = None
    channel_id: snowflakes.Snowflake | None = None
    topic: str = ""
    """What it is about. Up to 120 characters."""

    privacy_level: StageInstancePrivacyLevel | None = None
    discoverable_disabled: bool = False
    """Old. Discord no longer has a list of public talks."""

    guild_scheduled_event_id: snowflakes.Snowflake | None = None
    """The planned event that this talk belongs to."""
