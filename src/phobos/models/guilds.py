"""Servers and their roles. Discord calls a server a guild."""

from phobos import permissions as permissions_lib
from phobos.models import base
from phobos.models import channels as channels_lib
from phobos.models import snowflakes


class Role(base.Model, frozen=True, kw_only=True):
    """A group of people with the same rights."""

    id: snowflakes.Snowflake
    name: str = ""
    permissions: permissions_lib.Permissions = permissions_lib.Permissions(0)
    position: int = 0

    @property
    def mention(self) -> str:
        """Text that becomes a link to this role in a message."""
        return f"<@&{int(self.id)}>"


class Guild(base.Model, frozen=True, kw_only=True):
    """A server."""

    id: snowflakes.Snowflake
    name: str = ""
    owner_id: snowflakes.Snowflake | None = None
    unavailable: bool = False
    roles: tuple[Role, ...] = ()
    channels: tuple[channels_lib.Channel, ...] = ()
    """Only filled when the bot connects or joins."""
