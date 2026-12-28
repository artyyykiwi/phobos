"""Finds what Discord would refuse in an embed."""

from collections.abc import Collection, Iterable, Iterator
import datetime
import re
from typing import Final
import urllib.parse

from phobos.layouts import embeds as embeds_lib
from phobos.layouts import limits
from phobos.layouts import measures
from phobos.layouts import places

type _Texts = list[tuple[str, object, int]]
"""What each text is called, the text itself, and its limit."""

_WEBSITE: Final = ("http://", "https://")
_FILE: Final = "attachment://"
_STRANGE: Final = re.compile(r"[^a-z0-9]")


def check(
    embeds: Iterable[embeds_lib.Embed], *, files: Collection[str] = ()
) -> Iterator[str]:
    """Checks the embeds of one message, alone and together.

    Args:
        embeds: All of them.
        files: The names of the files in the same message.
    """
    embeds = tuple(embeds)
    yield from measures.count("embeds", embeds, limits.EMBEDS)
    together = 0
    for number, embed in enumerate(embeds, 1):
        name = "embed" if len(embeds) == 1 else f"embed {number}"
        problems = tuple(_find_wrong_kinds(name, embed))
        yield from problems
        if problems:
            continue
        frame, fields = _list_texts(name, embed), _list_fields(name, embed)
        yield from _measure(frame)
        if embed.timestamp is not None and embed.timestamp.tzinfo is None:
            yield f"{name} timestamp: it has no time zone"
        yield from _check_pictures(name, embed, files)
        yield from measures.count(
            f"{name} fields", embed.fields, limits.EMBED_FIELDS
        )
        yield from _measure(fields)
        together += sum(
            measures.count_letters(text) for _, text, _ in (*frame, *fields)
        )
    if together > limits.EMBEDS_TOGETHER:
        yield (
            f"embeds together: {together} characters, the limit is "
            f"{limits.EMBEDS_TOGETHER}"
        )


def _find_wrong_kinds(name: str, embed: embeds_lib.Embed) -> Iterator[str]:
    """Names what has the wrong type, so that the rest can trust it."""
    if not measures.is_a(embed, embeds_lib.Embed):
        yield f"{name}: {places.explain_kind(embed, 'a layouts.Embed')}"
        return
    yield from measures.check_color(name, embed.color)
    author = embeds_lib.find_author(embed)
    footer = embeds_lib.find_footer(embed)
    wanted: list[tuple[str, object, type, str]] = [
        ("url", embed.url, str, "a web address"),
        ("image", embed.image, str, "a web address"),
        ("thumbnail", embed.thumbnail, str, "a web address"),
        ("timestamp", embed.timestamp, datetime.datetime, "a datetime"),
        ("author", author, embeds_lib.Author, "a text or a layouts.Author"),
        ("footer", footer, embeds_lib.Footer, "a text or a layouts.Footer"),
    ]
    if not places.is_list(embed.fields):
        yield f"{name} {places.ask_for_list('fields')}"
    else:
        wanted += [
            (
                f"field {number}",
                field,
                embeds_lib.Field,
                "a layouts.Field(name, value)",
            )
            for number, field in enumerate(embed.fields, 1)
        ]
    for what, value, kind, text in wanted:
        if value is not None and not measures.is_a(value, kind):
            yield f"{name} {what}: {places.explain_kind(value, text)}"


def _check_pictures(
    name: str, embed: embeds_lib.Embed, files: Collection[str]
) -> Iterator[str]:
    """Names a picture that nobody would see.

    The address can be private, so this does not show it.
    """
    author = embeds_lib.find_author(embed)
    footer = embeds_lib.find_footer(embed)
    known = {_simplify(file) for file in files}
    for what, address in (
        ("image", embed.image),
        ("thumbnail", embed.thumbnail),
        ("author icon_url", author and author.icon_url),
        ("footer icon_url", footer and footer.icon_url),
    ):
        place = (address or "").strip().lower()
        if not place or place.startswith(_WEBSITE):
            continue
        if not place.startswith(_FILE):
            yield (
                f"{name} {what}: this text of {len(place)} characters is no "
                f"address. It has to start with https:// or {_FILE}. For the "
                "picture of a person, write user.avatar_url"
            )
        elif not files:
            yield (
                f"{name} {what}: {_FILE} needs a file in the same message, so "
                "add files=[layouts.File(name, data)]"
            )
        elif _simplify(place.removeprefix(_FILE)) not in known:
            yield (
                f"{name} {what}: no file of this message has the name behind "
                f"{_FILE}. It must be the same as in layouts.File(name, data)"
            )


def _simplify(name: str) -> str:
    """Leaves out what Discord may write in another way.

    It changes some signs in the name of a file, such as a space, and it
    can put a word before the name of a spoiler. So this never refuses a
    name that could work.
    """
    plain = _STRANGE.sub("", urllib.parse.unquote(name).lower())
    return plain.removeprefix("spoiler")


def _list_texts(name: str, embed: embeds_lib.Embed) -> _Texts:
    """Lists the texts around the fields."""
    author = embeds_lib.find_author(embed)
    footer = embeds_lib.find_footer(embed)
    return [
        (f"{name} {what}", measures.strip(text), limit)
        for what, text, limit in (
            ("title", embed.title, limits.EMBED_TITLE),
            ("description", embed.description, limits.EMBED_DESCRIPTION),
            ("author", author and author.name, limits.EMBED_AUTHOR),
            ("footer", footer and footer.text, limits.EMBED_FOOTER),
        )
    ]


def _list_fields(name: str, embed: embeds_lib.Embed) -> _Texts:
    """Lists the two texts of each field."""
    return [
        (f"{name} field {number} {what}", measures.strip(text), limit)
        for number, field in enumerate(embed.fields, 1)
        for what, text, limit in (
            ("name", field.name, limits.FIELD_NAME),
            ("value", field.value, limits.FIELD_VALUE),
        )
    ]


def _measure(texts: _Texts) -> Iterator[str]:
    for what, text, limit in texts:
        yield from measures.measure(what, text, limit)
