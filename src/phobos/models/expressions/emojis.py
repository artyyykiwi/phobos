"""Emojis: normal ones, and those that servers and apps upload."""

from phobos.models.basics import base
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.users import users


# On a button, a name must not be null. So nothing empty goes out.
class PartialEmoji(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """What is needed to show an emoji, such as on a button."""

    id: snowflakes.Snowflake | None = None
    """None for a normal emoji. Then `name` is the emoji itself."""

    name: str | None = None
    """None when the emoji of a reaction was deleted."""

    animated: bool = False
    """False also where Discord does not say it, as for a forum tag."""

    @property
    def mention(self) -> str:
        """Text that becomes this emoji in a message."""
        if self.id is None:
            return self.name or ""
        start = "a" if self.animated else ""
        return f"<{start}:{self.name or '_'}:{int(self.id)}>"

    @property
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
