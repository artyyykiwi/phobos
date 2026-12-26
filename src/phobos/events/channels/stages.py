"""Talks on a stage."""

from phobos import models
from phobos.events import base


class StageInstanceEvent(base.Event):
    """Something happened to one talk on a stage.

    These events need the intent `GUILDS`.
    """

    __slots__ = ()

    id: models.Snowflake
    guild_id: models.Snowflake | None
    channel_id: models.Snowflake | None
    topic: str


class StageInstanceCreate(
    models.StageInstance, StageInstanceEvent, frozen=True, kw_only=True
):
    """A talk has started."""


class StageInstanceUpdate(
    models.StageInstance, StageInstanceEvent, frozen=True, kw_only=True
):
    """A talk changed, such as its topic."""


class StageInstanceDelete(
    models.StageInstance, StageInstanceEvent, frozen=True, kw_only=True
):
    """A talk is over."""
