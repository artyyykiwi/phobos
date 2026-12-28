"""What all events have in common.

An event is a frozen struct. A group, such as `MessageEvent`, is a plain
class that names the fields its events share. msgspec refuses two bases
that both hold fields, and a plain class holds none.

An event that changes or deletes something has `weakref=True`. The cache
keeps what was there before as long as somebody has the event, and only
this lets it notice the end.
"""

from typing import Any, override

from phobos import models


class Event:
    """Anything that Discord tells the bot."""

    __slots__ = ()


class UnknownEvent(models.Model, Event, frozen=True, kw_only=True):
    """An event that is newer than this version of Phobos."""

    name: str
    """Discord's name, such as `MESSAGE_CREATE`."""

    data: bytes
    """The JSON as it came."""

    # The data may hold a token, and nobody can know where. So it is
    # left out here and in the output of the `rich` package.
    @override
    def __repr__(self) -> str:
        return f"UnknownEvent(name={self.name!r}, {len(self.data)} bytes)"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("name", self.name), ("size", len(self.data))]
