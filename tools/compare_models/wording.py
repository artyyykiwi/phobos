"""Understands how the documentation writes types.

There are about 200 spellings, such as `?string`, `array of [user](...)
objects` and `Map of Snowflakes to [partial member](...) objects`. What
is not understood becomes `Unread`, and never a guess.
"""

from collections.abc import Callable
import re

from compare_models import pages
from compare_models import shapes

type FindLink = Callable[[str], shapes.Shape | None]
"""Returns the object or the list behind a link or a title."""

_SIMPLE = {
    "string": shapes.Kind.TEXT,
    "strings": shapes.Kind.TEXT,
    "int": shapes.Kind.INTEGER,
    "integer": shapes.Kind.INTEGER,
    "integers": shapes.Kind.INTEGER,
    "float": shapes.Kind.NUMBER,
    "double": shapes.Kind.NUMBER,
    "number": shapes.Kind.NUMBER,
    "boolean": shapes.Kind.BOOLEAN,
    "snowflake": shapes.Kind.ID,
    "snowflakes": shapes.Kind.ID,
    "iso8601 timestamp": shapes.Kind.TIME,
    "is08601 timestamp": shapes.Kind.TIME,  # Written once with a zero.
    "null": shapes.Kind.NULL,
}
_FOOTNOTES = re.compile(r"(\s*(\\?\*|\\?\[\d+\\?\]))+$")
_ARTICLE = re.compile(r"^(a|an|one of|thread-specific)\s+", re.IGNORECASE)
_LIST = re.compile(r"^(array|list) of (two )?(?=\S)", re.IGNORECASE)
_MAP = re.compile(r"^map of snowflakes to ", re.IGNORECASE)
_DICTIONARY = re.compile(r"^dict(ionary)?\b", re.IGNORECASE)
_PARTIAL = re.compile(r"\bpartial\b", re.IGNORECASE)
_HAS_OPTIONS = re.compile(r"\bor\b|, \w+ for ")
_REMARK = re.compile(r"\s*\([^()]*\)\s*$")
_FIXED = re.compile(r"^`(\d+)`(,| for )")
_PERMISSIONS = re.compile(r"(^|_)permissions$|^allow$|^deny$")


TEXT = shapes.Plain(shapes.Kind.TEXT)
INTEGER = shapes.Plain(shapes.Kind.INTEGER)


def permissions_if_named(name: str, shape: shapes.Shape) -> shapes.Shape:
    """Recognizes permissions, which Discord only calls a string."""
    if shape == TEXT and _PERMISSIONS.search(name):
        return shapes.Plain(shapes.Kind.PERMISSIONS)
    return shape


def read(
    name: str, words: str, description: str, find: FindLink
) -> shapes.Shape:
    """Reads one type.

    Args:
        name: The field that has it.
        words: The cell with the type, without the first `?`.
        description: The cell that explains the field. It often says
            which list of values an integer comes from.
        find: Follows a link.
    """
    shape = _Reader(description, find).read(words)
    return permissions_if_named(name, shape)


class _Reader:
    """Reads the type of one field."""

    def __init__(self, description: str, find: FindLink) -> None:
        self._description = description
        self._find = find

    def read(self, words: str) -> shapes.Shape:
        """Reads a type, or a part of one."""
        text = words.strip()
        text = _FOOTNOTES.sub("", text)
        text = _without_remark(_ARTICLE.sub("", text))
        if several := _LIST.match(text):
            count = 2 if several[2] else None
            return shapes.Many(self.read(text[several.end() :]), count)
        if one := _MAP.match(text):
            value = self.read(text[one.end() :])
            return shapes.Table(value, shapes.Plain(shapes.Kind.ID))
        if _DICTIONARY.match(text):
            return self._read_dictionary(text)
        return self._read_one(text) or self._read_options(text)

    def _read_one(self, text: str) -> shapes.Shape | None:
        """Reads a type that is not made of others."""
        kind = _SIMPLE.get(pages.plain(text).lower())
        if kind is not None:
            return self._refine(shapes.Plain(kind))
        if pages.plain(text).lower() in {"object", "array"}:
            return self._read_bare(text)
        if text.lower().startswith("mixed"):
            return shapes.Plain(shapes.Kind.ANYTHING)
        return self._read_link(text)

    def _read_link(self, text: str) -> shapes.Shape | None:
        """Reads `partial [user](...) object`, with exactly one link."""
        found = pages.links(text)
        if not found:  # Such as `user object`, which has a heading.
            return self._find(pages.plain(text).lower())
        if len(found) > 1:
            return None
        if re.search(r"\bids\b", pages.plain(text), re.IGNORECASE):
            return shapes.Plain(shapes.Kind.ID)
        return self._mark_partial(self._find(found[0][1]), text)

    def _mark_partial(
        self, shape: shapes.Shape | None, text: str
    ) -> shapes.Shape | None:
        if isinstance(shape, shapes.Reference) and _PARTIAL.search(text):
            return shapes.Reference(shape.address, is_partial=True)
        return shape

    def _read_options(self, text: str) -> shapes.Shape:
        """Reads `string, integer, or double`."""
        if not _HAS_OPTIONS.search(text):
            return shapes.Unread(pages.plain(text))
        parts = re.split(r",\s*or\s+|,\s+|\s+or\s+", text)
        options = tuple(
            self.read(re.sub(r"\s+for\s.*", "", part)) for part in parts
        )
        if any(isinstance(option, shapes.Unread) for option in options):
            return shapes.Unread(pages.plain(text))
        return shapes.OneOf(options)

    def _read_dictionary(self, text: str) -> shapes.Shape:
        """Reads `dict<string, string>` and `dictionary with keys`."""
        plain = pages.plain(text).lower()
        key = self._read_link(text)  # A link in the type names the keys.
        if "locale" in plain or "<string, string>" in plain:
            return shapes.Table(TEXT, key or TEXT)
        value = re.search(r"value for each key is (.*)", self._description, 2)
        shape = self._read_link(value[1]) if value else None
        return shapes.Table(shape or shapes.Unread(pages.plain(text)), key)

    def _read_bare(self, text: str) -> shapes.Shape:
        """Reads a bare `object` or `array` from what explains it."""
        is_list = "array" in text.lower()
        found = pages.links(self._description)
        if found and not re.search(r"\bkeys?\b", self._description):
            shape = self._mark_partial(
                self._find(found[0][1]), self._description
            )
            if isinstance(shape, shapes.Reference):
                return shapes.Many(shape) if is_list else shape
        unread = shapes.Unread(pages.plain(text))
        return shapes.Many(unread) if is_list else shapes.Table(unread)

    def _refine(self, shape: shapes.Plain) -> shapes.Shape:
        """Reads what the description adds to an integer or a string."""
        if shape not in {TEXT, INTEGER}:
            return shape
        if shape == TEXT and "ISO8601" in self._description:
            return shapes.Plain(shapes.Kind.TIME)
        if shape == INTEGER and _is_in_seconds(self._description):
            return shapes.Plain(shapes.Kind.SECONDS)
        if fixed := _FIXED.match(self._description):
            return shapes.Fixed(int(fixed[1]))
        for _, target in pages.links(self._description):
            choice = self._find(target)
            if isinstance(choice, shapes.Choice):
                return shapes.Choice(choice.address, as_text=shape == TEXT)
        return shape


def _without_remark(text: str) -> str:
    """Removes `(shard_id, num_shards)`, but not the end of a link."""
    if text.endswith(")") and not re.search(r"\]\([^()]*\)$", text):
        return _REMARK.sub("", text)
    return text


def _is_in_seconds(description: str) -> bool:
    return bool(re.search(r"\bunix\b.*\bin seconds\b", description.lower()))
