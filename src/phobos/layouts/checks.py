"""Finds what Discord would refuse, before sending."""

import collections
from collections.abc import Iterable, Iterator, Sequence, Sized
from typing import Final

from phobos import errors
from phobos import models
from phobos.layouts import embeds as embeds_lib
from phobos.layouts import limits
from phobos.layouts import messages
from phobos.layouts import places as places_lib

_SENDS_DATA: Final = frozenset(
    {
        models.ButtonStyle.PRIMARY,
        models.ButtonStyle.SECONDARY,
        models.ButtonStyle.SUCCESS,
        models.ButtonStyle.DANGER,
    }
)
"""Buttons that tell the bot about a click."""


def check(message: messages.Message, *, stickers: Sequence[int] = ()) -> None:
    """Checks the sizes in a message, and the places of its parts.

    Discord has more rules than these. So it may still refuse a message,
    for example because a picture does not exist.

    Args:
        message: What somebody wants to send.
        stickers: The IDs of the stickers that come with it.

    Raises:
        errors.InvalidMessageError: Something does not fit. The error
            names every problem, not only the first.
    """
    if not _is_message(message):
        raise errors.InvalidMessageError(
            [f"{type(message)} is no message. Use layouts.Message(...)"]
        )
    problems = tuple(_find_problems(message, stickers))
    if problems:
        raise errors.InvalidMessageError(problems)


def _is_message(value: object) -> bool:
    """Whether it is one. Type checkers can miss a mistake."""
    return isinstance(value, messages.Message)


def _find_problems(
    message: messages.Message, stickers: Sequence[int]
) -> Iterator[str]:
    yield from _check_kind(message, stickers)
    yield from _count("stickers", stickers, limits.STICKERS)
    yield from _check_embeds(message.embeds)
    yield from _measure("content", message.content, limits.CONTENT)
    yield from _count("rows", message.components, limits.ROWS)
    yield from _check_parts(message)
    if message.poll is not None:
        yield from _check_poll(message.poll)
    yield from _check_files(message.files)
    yield from _check_mentions(message.mentions)


def _check_mentions(mentions: messages.Mentions) -> Iterator[str]:
    yield from _count(
        "roles to mention", set(mentions.roles), limits.MENTIONED_ROLES
    )
    if not isinstance(mentions.users, bool):
        yield from _count(
            "people to mention", set(mentions.users), limits.MENTIONED_PEOPLE
        )


def _measure(what: str, text: str | None, limit: int) -> Iterator[str]:
    size = len(text or "")
    if size > limit:
        yield f"{what}: {size} characters, the limit is {limit}"


def _count(what: str, items: Sized, limit: int) -> Iterator[str]:
    if len(items) > limit:
        yield f"{what}: {len(items)}, the limit is {limit}"


def _need(what: str, value: Sized | None) -> Iterator[str]:
    if not value:
        yield f"{what}: it cannot be empty"


def _check_kind(
    message: messages.Message, stickers: Sequence[int]
) -> Iterator[str]:
    """Checks that the message is classic or a layout, and not empty."""
    classic = {
        "content": message.content.strip(),
        "embeds": message.embeds,
        "components": message.components,
        "poll": message.poll,
    }
    found = [name for name, value in classic.items() if value]
    if message.layout and found:
        yield (
            f"a layout cannot hold {', '.join(found)} too, so use "
            "layouts.text, layouts.box and layouts.row for them"
        )
    if message.layout and stickers:
        yield (
            "a layout cannot come with stickers, so send them in a message "
            "of their own"
        )
    if not (message.layout or found or message.files or stickers):
        yield "it is empty, so give it some content"


def _check_embeds(embeds: Iterable[embeds_lib.Embed]) -> Iterator[str]:
    embeds = tuple(embeds)
    yield from _count("embeds", embeds, limits.EMBEDS)
    for number, embed in enumerate(embeds, 1):
        name = "embed" if len(embeds) == 1 else f"embed {number}"
        yield from _check_embed(name, embed)
    together = sum(
        len(text.strip()) for embed in embeds for text in _texts_of(embed)
    )
    if together > limits.EMBEDS_TOGETHER:
        yield (
            f"embeds together: {together} characters, the limit is "
            f"{limits.EMBEDS_TOGETHER}"
        )


def _check_embed(name: str, embed: embeds_lib.Embed) -> Iterator[str]:
    # Discord ignores spaces around these texts when it counts.
    title, description, author, footer, *fields = (
        text.strip() for text in _texts_of(embed)
    )
    yield from _measure(f"{name} title", title, limits.EMBED_TITLE)
    yield from _measure(
        f"{name} description", description, limits.EMBED_DESCRIPTION
    )
    yield from _measure(f"{name} author", author, limits.EMBED_AUTHOR)
    yield from _measure(f"{name} footer", footer, limits.EMBED_FOOTER)
    if embed.timestamp is not None and embed.timestamp.tzinfo is None:
        yield f"{name} timestamp: it has no time zone"
    yield from _count(f"{name} fields", embed.fields, limits.EMBED_FIELDS)
    pairs = zip(fields[::2], fields[1::2], strict=True)
    for number, (title, value) in enumerate(pairs, 1):
        field = f"{name} field {number}"
        yield from _measure(f"{field} name", title, limits.FIELD_NAME)
        yield from _measure(f"{field} value", value, limits.FIELD_VALUE)


def _texts_of(embed: embeds_lib.Embed) -> Iterator[str]:
    """Lists the texts that count for the limit of all embeds."""
    yield embed.title or ""
    yield embed.description or ""
    yield embed.author.name if embed.author else ""
    yield embed.footer.text if embed.footer else ""
    for field in embed.fields:
        yield field.name
        yield field.value


def _check_parts(message: messages.Message) -> Iterator[str]:
    """Checks the parts of both kinds of message, also nested ones."""
    classic = tuple(places_lib.find(places_lib.CLASSIC, message.components))
    layout = tuple(places_lib.find(places_lib.LAYOUT, message.layout))
    yield from places_lib.check((*classic, *layout))
    parts = [part for place in layout for part in place.parts]
    yield from _count("parts", parts, limits.LAYOUT_PARTS)
    text = "".join(
        part.content for part in parts if isinstance(part, models.TextDisplay)
    )
    yield from _measure("text in the layout", text, limits.LAYOUT_TEXT)
    parts += [part for place in classic for part in place.parts]
    for part in parts:
        yield from _check_part(part)
    yield from _check_twins(parts)


def _check_twins(parts: Sequence[models.Component]) -> Iterator[str]:
    """Checks that no two buttons or menus have the same data."""
    # The data can be private, so the problem names what people see.
    names = collections.defaultdict[str, list[str]](list)
    for part in parts:
        if isinstance(part, models.Button) and part.custom_id:
            names[part.custom_id].append(f"button {part.label or ''!r}")
        elif isinstance(part, models.SelectMenu) and part.custom_id:
            names[part.custom_id].append(f"menu {part.placeholder or ''!r}")
    for twins in names.values():
        if len(twins) > 1:
            yield (
                f"custom_id: {' and '.join(twins)} have the same, but each "
                "needs its own"
            )


def _check_part(part: models.Component) -> Iterator[str]:
    if isinstance(part, models.ActionRow):
        yield from _need("layouts.row", part.components)
        yield from _count("parts in a row", part.components, limits.ROW_PARTS)
        menus = [_is_menu(child) for child in part.components]
        if any(menus) and len(menus) > 1:
            yield "layouts.row: a menu must stand alone in its row"
    elif isinstance(part, models.Container):
        yield from _need("layouts.box", part.components)
    elif isinstance(part, models.Section):
        yield from _need("layouts.section", part.components)
        yield from _count(
            "texts in a section", part.components, limits.SECTION_TEXTS
        )
        if part.accessory is None:
            yield (
                "layouts.section: it needs a picture or a button beside it. "
                "For text alone, use layouts.text"
            )
    elif isinstance(part, models.TextDisplay):
        yield from _need("layouts.text", part.content)
    elif isinstance(part, models.Button):
        yield from _check_button(part)
    elif isinstance(part, models.SelectMenu):
        yield from _check_menu(part)
    elif isinstance(part, models.Thumbnail):
        yield from _check_picture(part)
    elif isinstance(part, models.MediaGallery):
        yield from _need("gallery", part.items)
        yield from _count(
            "pictures in a gallery", part.items, limits.GALLERY_PICTURES
        )
        for item in part.items:
            yield from _check_picture(item)


def _check_button(button: models.Button) -> Iterator[str]:
    if button.style in _SENDS_DATA:
        yield from _need("button data", button.custom_id)
    if button.style == models.ButtonStyle.LINK:
        yield from _need("button link", button.url)
    yield from _measure("button data", button.custom_id, limits.PART_DATA)
    yield from _measure("button label", button.label, limits.BUTTON_LABEL)
    yield from _measure("button link", button.url, limits.BUTTON_LINK)


def _is_menu(part: models.Component) -> bool:
    return isinstance(part, models.SelectMenu)


def _check_menu(menu: models.SelectMenu) -> Iterator[str]:
    yield from _need("menu data", menu.custom_id)
    yield from _measure("menu data", menu.custom_id, limits.PART_DATA)
    yield from _measure(
        "menu placeholder", menu.placeholder, limits.MENU_PLACEHOLDER
    )
    low, high = menu.min_values, menu.max_values
    if not (0 <= low <= high and 1 <= high <= limits.MENU_PICKS):
        yield (
            f"menu picks: {low} to {high}, but the most is "
            f"{limits.MENU_PICKS}, and the first number cannot be larger"
        )
    if low == 0 and menu.required:
        yield "menu picks: 0 needs required=False too"
    if isinstance(menu, models.StringSelect):
        yield from _check_options(menu.options)


def _check_options(options: Sequence[models.SelectOption]) -> Iterator[str]:
    yield from _need("menu options", options)
    yield from _count("menu options", options, limits.MENU_OPTIONS)
    for number, option in enumerate(options, 1):
        name = f"menu option {number}"
        yield from _need(f"{name} label", option.label)
        yield from _measure(f"{name} label", option.label, limits.OPTION_LABEL)
        yield from _need(f"{name} value", option.value)
        yield from _measure(f"{name} value", option.value, limits.OPTION_VALUE)
        yield from _measure(
            f"{name} description",
            option.description,
            limits.OPTION_DESCRIPTION,
        )
    if len({option.value for option in options}) < len(options):
        yield "menu options: two have the same value, but each needs its own"


def _check_picture(
    picture: models.Thumbnail | models.MediaGalleryItem,
) -> Iterator[str]:
    yield from _measure(
        "picture description", picture.description, limits.PICTURE_DESCRIPTION
    )


def _check_poll(poll: messages.Poll) -> Iterator[str]:
    yield from _need("poll question", poll.question)
    yield from _measure("poll question", poll.question, limits.POLL_QUESTION)
    yield from _need("poll answers", poll.answers)
    yield from _count("poll answers", poll.answers, limits.POLL_ANSWERS)
    for number, answer in enumerate(poll.answers, 1):
        name = f"poll answer {number}"
        yield from _need(name, answer)
        yield from _measure(name, answer, limits.POLL_ANSWER)
    if poll.hours > limits.POLL_HOURS:
        yield f"poll hours: {poll.hours}, the limit is {limits.POLL_HOURS}"
    if poll.hours < 1:
        yield f"poll hours: {poll.hours}, but one hour is the shortest"


def _check_files(files: Iterable[messages.File]) -> Iterator[str]:
    files = tuple(files)
    yield from _count("files", files, limits.FILES)
    for number, file in enumerate(files, 1):
        if not file.name or not file.name.isprintable():
            yield f"file {number} name: it is empty or has a line break"
        yield from _measure(
            f"file {number} description",
            file.description,
            limits.FILE_DESCRIPTION,
        )
