"""Small functions that you nest to build a layout."""

from collections.abc import Iterable, Sequence

from phobos import models
from phobos.layouts import messages


def layout(
    *parts: str | models.Component,
    files: Sequence[messages.File] = (),
    mentions: messages.Mentions = messages.Mentions(),  # noqa: B008 - It cannot change.
) -> messages.Message:
    """Builds a message from parts that stand below each other.

    Args:
        *parts: The parts, from top to bottom. A text is one too.
        files: Files that `attachment://` can name. Discord does not
            show the ones that no part names.
        mentions: Whom the message may ping.
    """
    return messages.Message(
        layout=_stack(parts), files=files, mentions=mentions
    )


def box(
    *parts: str | models.Component,
    color: int | None = None,
    spoiler: bool = False,
) -> models.Container:
    """Puts a frame around some parts.

    Args:
        *parts: The parts, from top to bottom. A text is one too.
        color: The colour of the bar at the side, such as `0x57F287` or
            `layouts.Color.GREEN`.
        spoiler: Hides the box until someone clicks on it.
    """
    return models.Container(
        components=_stack(parts), accent_color=color, spoiler=spoiler
    )


def text(content: str) -> models.TextDisplay:
    """Shows text. Markdown and mentions work as in a message.

    A `layout`, a `box` and a `section` also take the text alone.
    """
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
        components=tuple(map(_open, texts)),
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


def link(label: str, url: str) -> models.Button:
    """Makes a button that opens a website. The bot hears nothing of it.

    Example:
        await channel.send("Read more:", components=[link("Site", url)])

    Args:
        label: The text on the button, up to 80 characters.
        url: The address, such as `https://example.com`.
    """
    return models.Button(label=label, url=url, style=models.ButtonStyle.LINK)


def _stack(
    parts: Iterable[str | models.Component],
) -> tuple[models.Component, ...]:
    return tuple(_enlarge(_open(part)) for part in parts)


def _open[T](part: str | T) -> models.TextDisplay | T:
    """Turns a text into a part. All else stays as it is."""
    return text(part) if isinstance(part, str) else part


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
