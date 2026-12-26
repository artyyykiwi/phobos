"""Embeds, the classic boxes under a message."""

from collections.abc import Sequence
import datetime

from phobos import models


class Field(models.Model, frozen=True, kw_only=True, omit_defaults=True):
    """A title with a text below it."""

    name: str
    value: str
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


class Embed(models.Model, frozen=True, kw_only=True):
    """A box with a title, text, fields and pictures.

    A picture is a web address, or `attachment://` and the name of a
    file in the same message.
    """

    title: str | None = None
    description: str | None = None
    url: str | None = None
    """Where a click on the title leads."""

    color: int | None = None
    """Such as `0x5865F2`."""

    timestamp: datetime.datetime | None = None
    """It needs a time zone, such as `datetime.UTC`."""

    author: Author | None = None
    footer: Footer | None = None
    image: str | None = None
    """The large picture."""

    thumbnail: str | None = None
    """The small picture in the corner."""

    fields: Sequence[Field] = ()
