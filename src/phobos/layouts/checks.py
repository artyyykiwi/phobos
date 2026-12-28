"""Finds what Discord would refuse, before sending."""

import collections
from collections.abc import Buffer, Iterable, Iterator, Sequence
import os
from typing import Final, Literal

from phobos import errors
from phobos import models
from phobos.layouts import embed_checks
from phobos.layouts import limits
from phobos.layouts import measures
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


def check(
    message: messages.Message,
    *,
    stickers: Sequence[int] = (),
    edits: Literal["message", "answer"] | None = None,
) -> None:
    """Checks the sizes in a message, and the places of its parts.

    Discord has more rules than these. So it may still refuse a message,
    for example because a picture does not exist.

    Args:
        message: What somebody wants to send.
        stickers: The IDs of the stickers that come with it.
        edits: What it changes, if it is no new message. An edit cannot
            be silent. And only an `"answer"` can get a poll, because
            the bot may still be thinking there.

    Raises:
        errors.InvalidMessageError: Something does not fit. The error
            names every problem, not only the first.
    """
    if not measures.is_a(message, messages.Message):
        raise errors.InvalidMessageError(
            [f"{type(message)} is no message. Use layouts.Message(...)"]
        )
    problems = [
        places_lib.ask_for_list(word)
        for word in ("embeds", "components", "layout", "files")
        if not places_lib.is_list(getattr(message, word))
    ]
    problems += [] if problems else _find_problems(message, stickers, edits)
    if problems:
        raise errors.InvalidMessageError(problems)


def _find_problems(
    message: messages.Message, stickers: Sequence[int], edits: str | None
) -> Iterator[str]:
    yield from _check_kind(message, stickers)
    yield from _check_wishes(message, edits)
    yield from measures.count("stickers", stickers, limits.STICKERS)
    yield from embed_checks.check(
        message.embeds,
        files=[
            file.name
            for file in message.files
            if measures.is_a(file, messages.File)
            and measures.is_a(file.name, str)
        ],
    )
    yield from measures.measure("content", message.content, limits.CONTENT)
    yield from measures.count("rows", message.components, limits.ROWS)
    yield from _check_parts(message)
    if message.poll is not None:
        yield from _check_poll(message.poll)
    yield from _check_files(message.files)
    yield from _check_mentions(message.mentions)


def _check_wishes(
    message: messages.Message, edits: str | None
) -> Iterator[str]:
    """Checks what Discord would forget without a word."""
    if message.previews is False and message.embeds:
        yield (
            "previews=False hides every embed, also these. For a link "
            "without a preview, write < and > around the address"
        )
    if edits is not None and message.silent:
        yield "silent: only a new message can be silent, so leave it out"
    if edits == "message" and message.poll is not None:
        yield "poll: an old message cannot get one, so send a new message"


def _check_mentions(mentions: messages.Mentions) -> Iterator[str]:
    if not measures.is_a(mentions, messages.Mentions):
        reason = places_lib.explain_kind(mentions, "a layouts.Mentions")
        yield f"mentions: {reason}"
        return
    if not measures.is_a(mentions.everyone, bool):  # "no" would be true.
        reason = places_lib.explain_kind(mentions.everyone, "True or False")
        yield f"mentions everyone: {reason}"
    yield from _check_ids(
        "roles", mentions.roles, "roles to mention", limits.MENTIONED_ROLES
    )
    if not isinstance(mentions.users, bool):
        yield from _check_ids(
            "users",
            mentions.users,
            "people to mention",
            limits.MENTIONED_PEOPLE,
        )


def _check_ids(
    word: str, ids: Sequence[int], what: str, limit: int
) -> Iterator[str]:
    """Checks one of the two lists of `Mentions`."""
    if not places_lib.is_list(ids):
        yield f"mentions {places_lib.ask_for_list(word)}"
        return
    for one in ids:
        if not measures.is_a(one, int, str):
            reason = places_lib.explain_kind(one, "an ID, such as role.id")
            yield f"mentions {word}: {reason}"
            return
    yield from measures.count(what, set(ids), limit)


def _check_kind(
    message: messages.Message, stickers: Sequence[int]
) -> Iterator[str]:
    """Checks that the message is classic or a layout, and not empty."""
    classic = {
        "content": measures.strip(message.content),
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


def _check_parts(message: messages.Message) -> Iterator[str]:
    """Checks the parts of both kinds of message, also nested ones."""
    classic = tuple(places_lib.find(places_lib.CLASSIC, message.components))
    layout = tuple(places_lib.find(places_lib.LAYOUT, message.layout))
    yield from places_lib.check(classic, is_classic=True)
    yield from places_lib.check(layout)
    parts = [part for place in layout for part in place.parts]
    yield from measures.count("parts", parts, limits.LAYOUT_PARTS)
    text = "".join(
        part.content
        for part in parts
        if isinstance(part, models.TextDisplay)
        and measures.is_a(part.content, str)
    )
    yield from measures.measure("text in the layout", text, limits.LAYOUT_TEXT)
    parts += [part for place in classic for part in place.parts]
    for part in parts:
        yield from _check_part(part)
    yield from _check_twins(parts)


def _check_twins(parts: Sequence[models.Component]) -> Iterator[str]:
    """Checks that no two buttons or menus have the same data."""
    # The data can be private, and somebody may have entered the label.
    # So this counts them, as people see them from top to bottom.
    counts = collections.Counter[str]()
    names = collections.defaultdict[str, list[str]](list)
    for part in parts:
        if isinstance(part, models.Button):
            kind = "button"
        elif isinstance(part, models.SelectMenu):
            kind = "menu"
        elif isinstance(part, models.MenuActionItem):
            kind = "line"
        else:
            continue
        counts[kind] += 1
        if part.custom_id:
            names[part.custom_id].append(f"{kind} {counts[kind]}")
    for twins in names.values():
        if len(twins) > 1:
            yield (
                f"custom_id: {' and '.join(twins)} have the same, but each "
                "needs its own"
            )


def _check_part(part: models.Component) -> Iterator[str]:
    if isinstance(part, models.ActionRow):
        yield from measures.need("layouts.row", part.components)
        yield from measures.count(
            "parts in a row", part.components, limits.ROW_PARTS
        )
        menus = [_is_menu(child) for child in part.components]
        if any(menus) and len(menus) > 1:
            yield "layouts.row: a menu must stand alone in its row"
    elif isinstance(part, models.Container):
        yield from measures.need("layouts.box", part.components)
        yield from measures.check_color("layouts.box", part.accent_color)
    elif isinstance(part, models.Section):
        yield from measures.need("layouts.section", part.components)
        yield from measures.count(
            "texts in a section", part.components, limits.SECTION_TEXTS
        )
        if part.accessory is None:
            yield (
                "layouts.section: it needs a picture or a button beside it. "
                "For text alone, use layouts.text"
            )
    elif isinstance(part, models.TextDisplay):
        yield from _check_text(part)
    elif isinstance(part, models.Button):
        yield from _check_button(part)
    elif isinstance(part, models.SelectMenu):
        yield from _check_menu(part)
    elif isinstance(part, models.OverflowMenu | models.MenuActionItem):
        yield from _check_overflow(part)
    elif isinstance(part, models.Thumbnail):
        yield from _check_picture(part)
    elif isinstance(part, models.MediaGallery):
        yield from measures.need("gallery", part.items)
        yield from measures.count(
            "pictures in a gallery", part.items, limits.GALLERY_PICTURES
        )
        for item in part.items:
            yield from _check_picture(item)


def _check_text(part: models.TextDisplay) -> Iterator[str]:
    if measures.is_a(part.content, str):
        yield from measures.need("layouts.text", part.content)
    else:
        reason = places_lib.explain_kind(part.content, "a text")
        yield f"layouts.text: {reason}"


def _check_button(button: models.Button) -> Iterator[str]:
    if button.style in _SENDS_DATA and button.url:
        yield (
            "a button with a url needs style=models.ButtonStyle.LINK. "
            "layouts.link(label, url) does it for you"
        )
    elif button.style in _SENDS_DATA:
        yield from measures.need("button data", button.custom_id)
    if button.style == models.ButtonStyle.LINK:
        yield from measures.need("button link", button.url)
    yield from measures.measure(
        "button data", button.custom_id, limits.PART_DATA
    )
    yield from measures.measure(
        "button label", button.label, limits.BUTTON_LABEL
    )
    yield from measures.measure("button link", button.url, limits.BUTTON_LINK)


def _is_menu(part: models.Component) -> bool:
    return isinstance(part, models.SelectMenu)


def _check_menu(menu: models.SelectMenu) -> Iterator[str]:
    yield from measures.need("menu data", menu.custom_id)
    yield from measures.measure("menu data", menu.custom_id, limits.PART_DATA)
    yield from measures.measure(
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
    yield from measures.need("menu options", options)
    yield from measures.count("menu options", options, limits.MENU_OPTIONS)
    for number, option in enumerate(options, 1):
        name = f"menu option {number}"
        yield from measures.need(f"{name} label", option.label)
        yield from measures.measure(
            f"{name} label", option.label, limits.OPTION_LABEL
        )
        yield from measures.need(f"{name} value", option.value)
        yield from measures.measure(
            f"{name} value", option.value, limits.OPTION_VALUE
        )
        yield from measures.measure(
            f"{name} description",
            option.description,
            limits.OPTION_DESCRIPTION,
        )
    if len({option.value for option in options}) < len(options):
        yield "menu options: two have the same value, but each needs its own"


def _check_overflow(
    menu: models.OverflowMenu | models.MenuActionItem,
) -> Iterator[str]:
    """Checks the groups. Their lines are parts of their own."""
    if isinstance(menu, models.MenuActionItem):
        yield from _check_line(menu)
        return
    what = "overflow menu"
    yield from measures.need(f"{what} groups", menu.groups)
    yield from measures.count(
        f"{what} groups", menu.groups, limits.OVERFLOW_GROUPS
    )
    lines: list[models.Component] = []
    for number, group in enumerate(menu.groups, 1):
        name = f"{what} group {number}"
        if not places_lib.is_group(group):
            wanted = "a models.OverflowMenuGroup(components=[...])"
            yield f"{name}: {places_lib.explain_kind(group, wanted)}"
            continue
        yield from measures.need(name, group.components)
        yield from measures.measure(
            f"{name} label", group.label, limits.GROUP_LABEL
        )
        lines += group.components
    yield from measures.count(f"{what} lines", lines, limits.OVERFLOW_LINES)


def _check_line(line: models.MenuActionItem) -> Iterator[str]:
    """Checks one line of an overflow menu."""
    if line.style == models.MenuActionItemStyle.LINK:
        yield from measures.need("menu line link", line.url)
    elif line.url:
        yield (
            "a line of a menu with a url needs "
            "style=models.MenuActionItemStyle.LINK"
        )
    else:
        yield from measures.need("menu line data", line.custom_id)
    yield from measures.measure(
        "menu line data", line.custom_id, limits.PART_DATA
    )
    yield from measures.need("menu line label", line.label)
    yield from measures.measure(
        "menu line label", line.label, limits.LINE_LABEL
    )
    yield from measures.measure(
        "menu line description", line.description, limits.LINE_DESCRIPTION
    )
    yield from measures.measure("menu line link", line.url, limits.BUTTON_LINK)


def _check_picture(
    picture: models.Thumbnail | models.MediaGalleryItem,
) -> Iterator[str]:
    yield from measures.measure(
        "picture description", picture.description, limits.PICTURE_DESCRIPTION
    )


def _check_poll(poll: messages.Poll) -> Iterator[str]:
    if not measures.is_a(poll, messages.Poll):
        yield f"poll: {places_lib.explain_kind(poll, 'a layouts.Poll')}"
        return
    if not places_lib.is_list(poll.answers):
        yield f"poll {places_lib.ask_for_list('answers')}"
        return
    yield from measures.need("poll question", poll.question)
    yield from measures.measure(
        "poll question", poll.question, limits.POLL_QUESTION
    )
    yield from measures.need("poll answers", poll.answers)
    yield from measures.count(
        "poll answers", poll.answers, limits.POLL_ANSWERS
    )
    for number, answer in enumerate(poll.answers, 1):
        name = f"poll answer {number}"
        yield from measures.need(name, answer)
        yield from measures.measure(name, answer, limits.POLL_ANSWER)
    if not measures.is_a(poll.hours, int):
        yield f"poll hours: {places_lib.explain_kind(poll.hours, 'a number')}"
        return
    if poll.hours > limits.POLL_HOURS:
        yield f"poll hours: {poll.hours}, the limit is {limits.POLL_HOURS}"
    if poll.hours < 1:
        yield f"poll hours: {poll.hours}, but one hour is the shortest"


def _check_files(files: Iterable[messages.File]) -> Iterator[str]:
    files = tuple(files)
    yield from measures.count("files", files, limits.FILES)
    for number, file in enumerate(files, 1):
        what = f"file {number}"
        if not measures.is_a(file, messages.File):
            wanted = "a layouts.File, such as layouts.File.from_path(path)"
            yield f"{what}: {places_lib.explain_kind(file, wanted)}"
            continue
        if not measures.is_a(file.name, str):
            reason = places_lib.explain_kind(file.name, "a text")
            yield f"{what} name: {reason}"
        elif not file.name or not file.name.isprintable():
            yield f"{what} name: it is empty or has a line break"
        if not measures.is_a(file.data, Buffer):
            reason = places_lib.explain_kind(file.data, "bytes")
            yield f"{what} data: {reason}. {_explain_bytes(file.data)}"
        yield from measures.measure(
            f"{what} description", file.description, limits.FILE_DESCRIPTION
        )


def _explain_bytes(data: object) -> str:
    """Says how to get the bytes out of what somebody gave."""
    if hasattr(data, "getvalue"):
        return "Write buffer.getvalue()"
    if hasattr(data, "read"):
        return "Write file.read(), or layouts.File.from_path(path)"
    if isinstance(data, os.PathLike):
        return "Write layouts.File.from_path(path)"
    return "For a text, write text.encode()"
