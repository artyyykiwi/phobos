"""Emojis that people put under a message."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.expressions import emojis


class ReactionType(enums.OpenEnum):
    """How someone reacted."""

    NORMAL = 0
    BURST = 1
    """A super reaction, which plays an animation."""


class ReactionCountDetails(base.Model, frozen=True, kw_only=True):
    """How many reactions of each type there are."""

    burst: int = 0
    """Super reactions."""

    normal: int = 0


class Reaction(base.Model, frozen=True, kw_only=True):
    """One emoji under a message, and how often people used it."""

    emoji: emojis.PartialEmoji = emojis.PartialEmoji()
    count: int = 0
    """Normal and super reactions together."""

    count_details: ReactionCountDetails = ReactionCountDetails()
    me: bool = False
    """Whether the bot reacted with it."""

    me_burst: bool = False
    """Whether the bot used a super reaction."""

    burst_colors: tuple[str, ...] = ()
    """The colors of the super reaction, such as `#5865f2`."""
