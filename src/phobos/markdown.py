"""Writes the signs that Discord turns into links, times and code.

Here is only what is hard to do right by hand. For bold text, write
`f"**{text}**"`.

    from phobos import markdown

    name = markdown.escape(user.display_name)
    text = f"{name} starts {markdown.time(start, 'relative')}."
"""

from collections.abc import Mapping
import datetime
import math
import re
import types
from typing import Final, Literal, NamedTuple
import urllib.parse

type TimeStyle = Literal[
    "short_time",
    "medium_time",
    "short_date",
    "long_date",
    "short",
    "medium",
    "long",
    "full",
    "relative",
]
"""How `time` looks."""

_STYLES: Final[Mapping[str, str]] = types.MappingProxyType(
    {
        "short_time": "t",
        "medium_time": "T",
        "short_date": "d",
        "long_date": "D",
        "short": "s",
        "medium": "S",
        "long": "f",
        "full": "F",
        "relative": "R",
    }
)

# An address with a backslash in it leads nowhere, so it stays.
_SIGN: Final = re.compile(
    r"(?P<address><https?://[^\s<>]+>|https?://[^\s<>\[\]`*|\\]+)"
    r"|[\\*_~|`\[\]<]"
)
_LINE_SIGN: Final = re.compile(
    r"^([ \t]*(?=[#>+-])|[ \t]*[0-9]+(?=[.)]))", re.MULTILINE
)

_FENCE: Final = "```"
_CLOSING: Final = f"\n{_FENCE}"
_LANGUAGE: Final = r"[\w+.#-]{1,20}"
# A backslash takes the meaning from the sign behind it.
_OPENING: Final = re.compile(
    rf"\\.|(?P<fence>{_FENCE})(?:(?P<language>{_LANGUAGE})\n)?", re.DOTALL
)
_LONGEST_OPENING: Final = 24
_SMALLEST_LIMIT: Final = 50
"""Both lines around a block fit in here, and some text too."""


def escape(text: str) -> str:
    """Shows a text as it is, also with stars or lines in it.

    Use it for everything that people wrote, such as their names. It
    puts a backslash before `*`, `_`, `~`, `|`, `[`, `]`, `<`, the
    backslash and the sign for code. So nobody can hide a link behind
    other words. At the start of a line, it does so for titles, quotes
    and lists too.

    Web addresses and line breaks stay as they are. Inside a code block,
    use `code_block` and not this.

    It does not decide who gets a ping. `layouts.Mentions` does.

    Example:
        await context.respond(f"Hi, {markdown.escape(user.username)}!")
    """
    text = _SIGN.sub(lambda sign: sign["address"] or f"\\{sign[0]}", text)
    return _LINE_SIGN.sub(r"\1\\", text)


def time(
    moment: datetime.datetime | datetime.timedelta,
    style: TimeStyle = "long",
) -> str:
    """Shows a time to everyone in their own language and time zone.

    Example:
        in_two_hours = datetime.timedelta(hours=2)
        text = f"We start {markdown.time(in_two_hours, 'relative')}."

    Args:
        moment: A time with a time zone, or how long it is from now.
        style: `"relative"` is such as "in 2 hours", and changes by
            itself. `"long"` has the date and the time, and `"full"`
            the day of the week too. `"short"` and `"medium"` have the
            date in numbers. `"short_time"`, `"medium_time"`,
            `"short_date"` and `"long_date"` are only one of both.

    Raises:
        ValueError: The time has no time zone, or there is no such
            style.
    """
    if style not in _STYLES:
        raise ValueError(
            f"This text of {len(style)} characters is no style. Use one of "
            f"{', '.join(_STYLES)}."
        )
    if isinstance(moment, datetime.timedelta):
        moment = datetime.datetime.now(datetime.UTC) + moment
    if moment.utcoffset() is None:
        raise ValueError(
            "The time has no time zone, so nobody knows when it is. Use "
            "datetime.datetime.now(datetime.UTC), or add tzinfo=datetime.UTC."
        )
    return f"<t:{math.floor(moment.timestamp())}:{_STYLES[style]}>"


def code_block(text: str, language: str = "") -> str:
    """Shows a text as code, whatever signs are in it.

    If the text has the end of a code block in it, it could leave the
    block. So this puts a space without a width between such signs.

    Args:
        text: The code. For a long one, use `split` on the result.
        language: Such as `python`. Then Discord may color the code.

    Raises:
        ValueError: This is no name of a language.
    """
    if language and not re.fullmatch(_LANGUAGE, language):
        raise ValueError(
            f"This text of {len(language)} characters is no language. Write "
            "its short name, such as 'python', and the code first: "
            "code_block(text, language)."
        )
    safe = re.sub(r"`{3,}", lambda signs: "\u200b".join(signs[0]), text)
    return f"{_FENCE}{language}\n{safe}{_CLOSING}"


def link(label: str, url: str, *, preview: bool = True) -> str:
    """Shows a link with words of your own.

    Args:
        label: What people see. A bracket in it does no harm.
        url: Where it leads, such as `https://example.com`.
        preview: Whether Discord may show a preview of the page.

    Raises:
        ValueError: The label is empty, or this is no web address.
    """
    if not label.strip():
        raise ValueError("A link needs a label that people can see.")
    if not re.match(r"https?://\S", url):
        raise ValueError(
            f"This text of {len(url)} characters is no web address. It has "
            "to start with https://"
        )
    label = re.sub(
        r"\\.|[\[\]\\]",
        lambda sign: sign[0] if len(sign[0]) > 1 else f"\\{sign[0]}",
        label,
        flags=re.DOTALL,
    )
    url = re.sub(r"[\s()<>]", lambda sign: urllib.parse.quote(sign[0]), url)
    return f"[{label}]({url})" if preview else f"[{label}](<{url}>)"


def split(text: str, limit: int = 2000) -> list[str]:
    """Cuts a long text into pieces that fit into one message each.

    It cuts at the end of a line. If there is none, it cuts at a space,
    and without a space anywhere. A code block that is too long ends in
    one piece, and begins again in the next one. Bold text and quotes do
    not begin again.

    Example:
        for part in markdown.split(story):
            await channel.send(part)

    Args:
        text: The text. An empty one has no pieces.
        limit: How many characters a piece can have. A message has
            2,000, and the description of an embed 4,096.

    Raises:
        ValueError: The limit is below 50.
    """
    if limit < _SMALLEST_LIMIT:
        raise ValueError(
            f"The limit is {limit}, but {_SMALLEST_LIMIT} is the smallest."
        )
    if len(text) <= limit:
        return [text] if text.strip() else []
    pieces: list[str] = []
    opening = ""
    while text:
        end, block = _find_end(text, opening, limit)
        if text[block.inside : end].strip():
            closing = _CLOSING if block.opening else ""
            pieces.append(f"{opening}{text[:end]}{closing}")
        text = text[end:].removeprefix("\n")
        opening = block.opening
        # The block ends here anyway. Do not begin an empty one.
        if opening and text.lstrip().startswith(_FENCE):
            text = text.lstrip().removeprefix(_FENCE).removeprefix("\n")
            opening = ""
    return pieces


class _Block(NamedTuple):
    """The code block at some place in a text."""

    opening: str = ""
    """The line that opens it again. It is empty outside of a block."""

    start: int = 0
    """Where it begins. It is 0 too if it began in an earlier piece."""

    inside: int = 0
    """Where its text begins."""


def _find_end(text: str, opening: str, limit: int) -> tuple[int, _Block]:
    """Finds where a piece ends, and which block is open there."""
    room = limit - len(opening)
    end = _find_gap(text, room)
    block = _follow(text, end, opening)
    if not block.opening:
        return end, block
    room -= len(_CLOSING)
    end = _find_gap(text, room)
    block = _follow(text, end, opening)
    if block.start and not text[block.inside : end].strip():
        # Nothing of the block fits, so it can wait.
        return block.start, _Block()
    return end, block


def _find_gap(text: str, room: int) -> int:
    """Finds the best place for a cut. It is never at the very start."""
    if len(text) <= room:
        return len(text)
    line_end = text.rfind("\n", 1, room + 1)
    if line_end > 0:
        return line_end
    space = text.rfind(" ", 1, room)
    if space > 0:
        return space + 1
    end = room
    while end > 1 and text[end - 1] in "\\`":  # They stay together.
        end -= 1
    return end if end > 1 else room


def _follow(text: str, end: int, opening: str) -> _Block:
    """Reads a text up to a place, and returns the open block."""
    block = _Block(opening)
    place = 0
    while True:
        if block.opening:
            place = text.find(_FENCE, place, end)
            if place < 0:
                return block
            place += len(_FENCE)
            block = _Block()
        found = _OPENING.search(text, place, end + _LONGEST_OPENING)
        if found is None or found.start() >= end:
            return block
        place = found.end()
        if found["fence"]:
            language = found["language"] or ""
            block = _Block(f"{_FENCE}{language}\n", found.start(), place)
