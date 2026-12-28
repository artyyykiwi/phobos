"""Embeds, the classic boxes under a message."""

from collections.abc import Sequence
import datetime
import enum

from phobos import models


class Color(enum.IntEnum):
    """Some colors by name. Each is a number, so any other works too.

    Example:
        layouts.Embed("Done", color=layouts.Color.GREEN)
    """

    BLURPLE = 0x5865F2
    """The blue of Discord itself."""

    BLUE = 0x3498DB
    GREEN = 0x57F287
    YELLOW = 0xFEE75C
    ORANGE = 0xE67E22
    RED = 0xED4245
    PINK = 0xEB459E
    PURPLE = 0x9B59B6
    GREY = 0x95A5A6
    WHITE = 0xFFFFFF


# The classes with a `_` hold what may stand without its name. Without
# `kw_only`, the fields below it would need none either.
class _Pair(models.Model, frozen=True, omit_defaults=True):
    name: str
    value: str


class Field(_Pair, frozen=True, kw_only=True, omit_defaults=True):
    """A title with a text below it: `Field("Speed", "4 cm/s")`."""

    inline: bool = False
    """Whether other fields may stand beside this one."""


class Author(models.Model, frozen=True, kw_only=True, omit_defaults=True):
    """The small line above the title."""

    name: str
    url: str | None = None
    icon_url: str | None = None


class Footer(models.Model, frozen=True, kw_only=True, omit_defaults=True):
    """The small line at the bottom."""

    text: str
    icon_url: str | None = None


class _Texts(models.DraftEmbed, frozen=True):
    title: str | None = None
    description: str | None = None


class Embed(_Texts, frozen=True, kw_only=True):
    """A box with a title, text, fields and pictures.

    A picture is a web address, or `attachment://` and the name of a
    file in the same message.

    Example:
        layouts.Embed("Curiosity", "On its way.", footer="From orbit")
    """

    url: str | None = None
    """Where a click on the title leads."""

    color: int | None = None
    """Such as `0x5865F2`, or one from `Color`."""

    timestamp: datetime.datetime | None = None
    """It needs a time zone, such as `datetime.UTC`."""

    author: Author | str | None = None
    """A text is the name of an `Author` without a link or a picture."""

    footer: Footer | str | None = None
    """A text is that of a `Footer` without a picture."""

    image: str | None = None
    """The large picture."""

    thumbnail: str | None = None
    """The small picture in the corner."""

    fields: Sequence[Field] = ()


def find_author(embed: Embed) -> Author | None:
    """Returns the line above the title, also if it is only a text."""
    author = embed.author
    return Author(name=author) if isinstance(author, str) else author


def find_footer(embed: Embed) -> Footer | None:
    """Returns the line at the bottom, also if it is only a text."""
    footer = embed.footer
    return Footer(text=footer) if isinstance(footer, str) else footer
