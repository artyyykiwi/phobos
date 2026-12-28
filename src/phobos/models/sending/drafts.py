"""What people prepare before they send it.

The classes behind these lie in `phobos.layouts`, which knows how they
have to look. Here is only what the methods of models need to name.
"""

from collections.abc import Sequence
from typing import TypedDict

from phobos.models.basics import base
from phobos.models.components import components as components_lib


class Draft(base.Model, frozen=True, kw_only=True):
    """A message that is not sent yet.

    Write a `layouts.Message`, or only a `layouts.Embed`.
    """


class DraftEmbed(Draft, frozen=True, kw_only=True):
    """An embed that is not sent yet. Write a `layouts.Embed`."""


class DraftPoll(base.Model, frozen=True, kw_only=True):
    """A poll that is not sent yet. Write a `layouts.Poll`."""


class DraftMentions(base.Model, frozen=True, kw_only=True):
    """Whom a new message may ping. Write a `layouts.Mentions`."""


class Upload(base.Model, frozen=True, kw_only=True):
    """A file that is not sent yet. Write a `layouts.File`."""


class MessageParts(TypedDict, total=False):
    """What else a message can have, by name.

    Every call that takes a text takes these words too:

        await channel.send("The map", files=[file], silent=True)

    They join a `layouts.Message`. Lists are added, and all else can be
    said only once.
    """

    embeds: Sequence[DraftEmbed]
    """Up to 10 `layouts.Embed`."""

    files: Sequence[Upload]
    """Up to 10 `layouts.File`."""

    components: Sequence[components_lib.Component]
    """Buttons and menus. See `layouts.Message.components`."""

    poll: DraftPoll | None
    """A `layouts.Poll`."""

    mentions: DraftMentions
    """Whom the message may ping, as `layouts.Mentions`."""

    silent: bool
    """Whether it arrives without a sound. Only for a new message."""

    previews: bool | None
    """Whether links have a preview. See `layouts.Message.previews`."""
