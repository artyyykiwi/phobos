"""People, bots, and their place in a server."""

import datetime

from phobos import permissions as permissions_lib
from phobos.models import base
from phobos.models import snowflakes


class User(base.Model, frozen=True, kw_only=True):
    """A person or a bot."""

    id: snowflakes.Snowflake
    username: str = ""
    global_name: str | None = None
    avatar: str | None = None
    bot: bool = False

    @property
    def display_name(self) -> str:
        """The name that Discord shows outside a server."""
        return self.global_name or self.username

    @property
    def mention(self) -> str:
        """Text that becomes a link to this person in a message."""
        return f"<@{int(self.id)}>"


class Member(base.Model, frozen=True, kw_only=True):
    """What one server knows about a person."""

    user: User | None = None
    """Missing in message events, where the author is beside it."""

    nick: str | None = None
    roles: tuple[snowflakes.Snowflake, ...] = ()
    joined_at: datetime.datetime | None = None

    permissions: permissions_lib.Permissions | None = None
    """All rights in this channel. Only interactions have them."""
