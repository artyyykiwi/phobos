"""Short sounds that people play in a voice channel."""

from phobos.models.basics import base
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.expressions import emojis
from phobos.models.expressions import expression_actions
from phobos.models.users import users


class SoundboardSound(
    expression_actions.SoundActions, base.Model, frozen=True, kw_only=True
):
    """A sound from Discord, or one that a server uploaded."""

    sound_id: snowflakes.Snowflake
    name: str = ""
    volume: float = 1.0
    """From 0 to 1."""

    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one."""

    guild_id: snowflakes.Snowflake | None = None
    """None for a sound from Discord."""

    available: bool = True
    """False when the server lost the boosts that it needs."""

    user: users.User | None = None
    """Who uploaded it. Only bots that may change sounds see it."""

    @property
    def url(self) -> str:
        """The file, as MP3 or Ogg."""
        return f"{images.HOST}/soundboard-sounds/{int(self.sound_id)}"

    @property
    def emoji(self) -> emojis.PartialEmoji | None:
        """The emoji to show. None if nobody chose one."""
        if self.emoji_id is None and self.emoji_name is None:
            return None
        return emojis.PartialEmoji(id=self.emoji_id, name=self.emoji_name)
