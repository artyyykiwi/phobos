"""Emojis: normal ones, and those that servers and apps upload."""

import datetime
from typing import override

from phobos.models.basics import base
from phobos.models.basics import images
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.expressions import expression_actions
from phobos.models.users import users


# On a button, a name must not be null. So nothing empty goes out.
class PartialEmoji(
    expression_actions.EmojiActions,
    mentions.Mentionable,
    base.Model,
    frozen=True,
    kw_only=True,
    omit_defaults=True,
):
    """What is needed to show an emoji, such as on a button.

    A normal emoji is equal to its text, so `event.emoji == "👍"` works.
    One that somebody uploaded is equal to everything with the same ID,
    whatever its name. It is equal to no text: compare `emoji.id`, or
    `str(emoji)` with `<:name:id>`.
    """

    id: snowflakes.Snowflake | None = None
    """None for a normal emoji. Then `name` is the emoji itself."""

    name: str | None = None
    """None when the emoji of a reaction was deleted."""

    animated: bool = False
    """False also where Discord does not say it, as for a forum tag."""

    # msgspec has a `!=` of its own, which would not ask `__eq__`.
    __ne__ = object.__ne__

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, str):
            return self.id is None and self.name == other
        if not isinstance(other, PartialEmoji):
            return NotImplemented
        if self.id is None and other.id is None:
            return self.name == other.name
        return self.id == other.id

    @override
    def __hash__(self) -> int:
        return hash(self.name if self.id is None else self.id)

    @property
    @override
    def mention(self) -> str:
        """Text that becomes this emoji in a message."""
        if self.id is None:
            return self.name or ""
        start = "a" if self.animated else ""
        return f"<{start}:{self.name or '_'}:{int(self.id)}>"

    @property
    def created_at(self) -> datetime.datetime | None:
        """When somebody uploaded it. A normal emoji has no such day."""
        return self.id.created_at if self.id else None

    @property
    @override
    def url(self) -> str | None:
        """The picture. A normal emoji has none."""
        if self.id is None:
            return None
        address = f"{images.HOST}/emojis/{int(self.id)}.webp"
        return f"{address}?animated=true" if self.animated else address


class Emoji(PartialEmoji, frozen=True, kw_only=True):
    """An emoji that a server or an app uploaded."""

    roles: tuple[snowflakes.Snowflake, ...] = ()
    """Who may use it. Empty means everyone."""

    user: users.User | None = None
    """Who uploaded it. Only bots that may change emojis see it."""

    require_colons: bool = True
    managed: bool = False
    """Whether an integration such as Twitch looks after it."""

    available: bool = True
    """False when the server lost the boosts that it needs."""
