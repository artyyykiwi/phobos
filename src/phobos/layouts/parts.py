"""Small functions that you nest to build a layout."""

from collections.abc import Iterable, Sequence

from phobos import models
from phobos.layouts import messages


def layout(
    *parts: models.Component,
    files: Sequence[messages.File] = (),
    mentions: messages.Mentions = messages.Mentions(),  # noqa: B008 - It cannot change.
) -> messages.Message:
    """Builds a message from parts that stand below each other.

    Args:
        *parts: The parts, from top to bottom.
        files: Files that `attachment://` can name. Discord does not
            show the ones that no part names.
        mentions: Whom the message may ping.
    """
    return messages.Message(
        layout=_stack(parts), files=files, mentions=mentions
    )


def box(
    *parts: models.Component, color: int | None = None, spoiler: bool = False
) -> models.Container:
    """Puts a frame around some parts.

    Args:
        *parts: The parts, from top to bottom.
        color: The colour of the bar at the side, such as `0x57F287`.
        spoiler: Hides the box until someone clicks on it.
    """
    return models.Container(
        components=_stack(parts), accent_color=color, spoiler=spoiler
    )


def text(content: str) -> models.TextDisplay:
    """Shows text. Markdown and mentions work as in a message."""
    return models.TextDisplay(content=content)


def section(
    *texts: str | models.TextDisplay, beside: models.Component
) -> models.Section:
    """Shows up to three texts with something beside them.

    Args:
        *texts: The texts, from top to bottom.
        beside: A picture or a button.
    """
    return models.Section(
        components=tuple(
            text(one) if isinstance(one, str) else one for one in texts
        ),
        accessory=beside,
    )


def picture(
    url: str, *, description: str | None = None, spoiler: bool = False
) -> models.Thumbnail:
    """Shows a picture: small beside a section, and large elsewhere.

    It cannot stand in a `models.CollapsibleItem`. Use a
    `models.MediaGallery` there.

    Args:
        url: A web address, or `attachment://` and the name of a file in
            the same message.
        description: Read aloud to people who cannot see the picture.
        spoiler: Hides the picture until someone clicks on it.
    """
    return models.Thumbnail(
        media=models.Media(url=url), description=description, spoiler=spoiler
    )


def separator(*, line: bool = True, large: bool = False) -> models.Separator:
    """Leaves space between two parts.

    Args:
        line: Draws a line in the middle.
        large: Leaves more space.
    """
    size = models.SeparatorSpacing
    return models.Separator(
        divider=line, spacing=size.LARGE if large else size.SMALL
    )


def row(*parts: models.Component) -> models.ActionRow:
    """Puts up to five buttons, or one menu, next to each other."""
    return models.ActionRow(components=parts)


def _stack(parts: Iterable[models.Component]) -> tuple[models.Component, ...]:
    return tuple(_enlarge(part) for part in parts)


def _enlarge(part: models.Component) -> models.Component:
    """Makes a gallery of a small picture.

    Discord takes the small kind only beside a section.
    """
    if not isinstance(part, models.Thumbnail):
        return part
    return models.MediaGallery(
        items=(
            models.MediaGalleryItem(
                media=part.media,
                description=part.description,
                spoiler=part.spoiler,
            ),
        )
    )
