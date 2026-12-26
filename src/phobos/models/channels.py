"""Places for messages and voice."""

from phobos.models import base
from phobos.models import enums
from phobos.models import snowflakes

_HIDDEN_NAME = "___hidden___"
_HIDDEN_FLAG = 1 << 17


class ChannelType(enums.OpenEnum):
    """What kind of channel it is."""

    GUILD_TEXT = 0
    DM = 1
    GUILD_VOICE = 2
    GROUP_DM = 3
    GUILD_CATEGORY = 4
    GUILD_ANNOUNCEMENT = 5
    ANNOUNCEMENT_THREAD = 10
    PUBLIC_THREAD = 11
    PRIVATE_THREAD = 12
    GUILD_STAGE_VOICE = 13
    GUILD_DIRECTORY = 14
    GUILD_FORUM = 15
    GUILD_MEDIA = 16


class Channel(base.Model, frozen=True, kw_only=True):
    """A place for messages or voice."""

    id: snowflakes.Snowflake
    type: ChannelType = ChannelType.GUILD_TEXT
    name: str | None = None
    guild_id: snowflakes.Snowflake | None = None
    parent_id: snowflakes.Snowflake | None = None
    topic: str | None = None
    position: int = 0
    flags: int = 0

    @property
    def is_hidden(self) -> bool:
        """Whether the bot may not see this channel.

        Discord then sends a placeholder as the name.
        """
        return bool(self.flags & _HIDDEN_FLAG) or self.name == _HIDDEN_NAME

    @property
    def mention(self) -> str:
        """Text that becomes a link to this channel in a message."""
        return f"<#{int(self.id)}>"
