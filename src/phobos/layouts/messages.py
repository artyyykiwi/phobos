"""The message itself, and what goes into it besides embeds."""

from collections.abc import Sequence
import os
import pathlib
from typing import Any, Self, override

import msgspec

from phobos import models
from phobos.layouts import embeds as embeds_lib
from phobos.layouts import places
from phobos.layouts import rows


# The classes with a `_` hold what may stand without its name.
class _Contents(models.Upload, frozen=True):
    name: str
    data: bytes


class File(_Contents, frozen=True, kw_only=True):
    """A file to upload, as in `File("map.png", data)`."""

    description: str | None = None
    """Read aloud to people who cannot see the picture."""

    spoiler: bool = False
    """Whether it stays hidden until someone clicks on it."""

    @classmethod
    def from_path(
        cls,
        path: str | os.PathLike[str],
        *,
        name: str | None = None,
        description: str | None = None,
        spoiler: bool = False,
    ) -> Self:
        """Reads a file from the disk.

        It reads at once, and the whole bot waits for a moment. For a
        large file, let a thread do it:

            file = await asyncio.to_thread(layouts.File.from_path, path)

        Args:
            path: Where it is.
            name: What people see, and what `attachment://` needs.
                Without it, the name on the disk.
            description: Read aloud to people who cannot see the
                picture.
            spoiler: Whether it stays hidden until someone clicks on it.

        Raises:
            OSError: It is not there, or nobody may read it.
        """
        place = pathlib.Path(path)
        return cls(
            place.name if name is None else name,
            place.read_bytes(),
            description=description,
            spoiler=spoiler,
        )

    @override
    def __repr__(self) -> str:
        return f"File(name={self.name!r}, {len(self.data)} bytes)"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("name", self.name), ("size", len(self.data))]


class _Question(models.DraftPoll, frozen=True):
    question: str
    answers: Sequence[str]


class Poll(_Question, frozen=True, kw_only=True):
    """A question with answers to pick from.

    Example:
        layouts.Poll("Where do we land?", ["Jezero", "Gale"], hours=48)
    """

    hours: int = 24
    multiple: bool = False
    """Whether people may pick several answers."""


class Mentions(models.DraftMentions, frozen=True, kw_only=True):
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


class _Text(models.Draft, frozen=True):
    content: str = ""


class Message(_Text, frozen=True, kw_only=True):
    """What to send. It is classic, or it is a layout.

    A classic message has text, embeds, a poll and buttons. A layout has
    only parts, and `layouts.layout` is the easy way to it.

    Example:
        layouts.Message("Look at this:", embeds=[card])
    """

    embeds: Sequence[embeds_lib.Embed] = ()
    components: Sequence[models.Component] = ()
    """The buttons and menus under a classic message.

    Phobos puts buttons next to each other, up to five in a row, and
    each menu into a row alone. A `layouts.row` stays as it is.
    """

    poll: Poll | None = None

    layout: Sequence[models.Component] = ()
    """The parts of a layout."""

    files: Sequence[File] = ()
    mentions: Mentions = Mentions()
    silent: bool = False
    """Whether it arrives without a sound and without a notification.

    Only a new message can be silent, so an edit refuses this.
    """

    previews: bool | None = None
    """Whether Discord shows a preview of the links in the text.

    False hides them. None says nothing: a new message has them, and an
    edit leaves this as it was. True shows them again after an edit. An
    edit with `embeds` does that too, because Discord hides both alike.
    """

    def __post_init__(self) -> None:
        """Gives a row to each button and menu that has none."""
        if places.is_list(self.components):
            parts = tuple(self.components)
            arranged = rows.arrange(parts)
            if arranged != parts:
                msgspec.structs.force_setattr(self, "components", arranged)
