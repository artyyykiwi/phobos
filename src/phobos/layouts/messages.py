"""The message itself, and what goes into it besides embeds."""

from collections.abc import Sequence
from typing import Any, override

from phobos import models
from phobos.layouts import embeds as embeds_lib


class File(models.Upload, frozen=True, kw_only=True):
    """A file to upload."""

    name: str
    data: bytes
    description: str | None = None
    """Read aloud to people who cannot see the picture."""

    @override
    def __repr__(self) -> str:
        return f"File(name={self.name!r}, {len(self.data)} bytes)"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("name", self.name), ("size", len(self.data))]


class Poll(models.Model, frozen=True, kw_only=True):
    """A question with answers to pick from."""

    question: str
    answers: Sequence[str]
    hours: int = 24
    multiple: bool = False
    """Whether people may pick several answers."""


class Mentions(models.Model, frozen=True, kw_only=True):
    """Whom a message may ping.

    People only, unless you say more. So text that the bot repeats
    cannot ping a whole server.
    """

    users: bool | Sequence[int] = True
    """Everybody whose name is in the text, or only these IDs."""

    roles: Sequence[int] = ()
    """The IDs of the roles that it may ping."""

    everyone: bool = False
    """Both `@everyone` and `@here`."""


class Message(models.Draft, frozen=True, kw_only=True):
    """What to send. It is classic, or it is a layout.

    A classic message has text, embeds, a poll and rows of buttons. A
    layout has only parts, and `layouts.layout` is the easy way to it.
    """

    content: str = ""
    embeds: Sequence[embeds_lib.Embed] = ()
    components: Sequence[models.Component] = ()
    """Rows of buttons under a classic message."""

    poll: Poll | None = None

    layout: Sequence[models.Component] = ()
    """The parts of a layout."""

    files: Sequence[File] = ()
    mentions: Mentions = Mentions()
