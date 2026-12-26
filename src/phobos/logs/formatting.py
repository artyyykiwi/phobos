"""Writes a record of the log as one readable line."""

import logging
import re
import textwrap
from typing import Final, override

_TIME: Final = "%Y-%m-%d %H:%M:%S"
_INDENT: Final = "    "

# About 4:1 against black and against white, so everybody can read them.
_GREY: Final = "38;5;244"
_PINK: Final = "38;5;133"
_COLORS: Final = (
    (logging.CRITICAL, "1;97;41"),
    (logging.ERROR, "31"),
    (logging.WARNING, "33"),
    (logging.INFO, "32"),
)
"""The color from each level on. What is below all of them is grey."""

_CONTROLS: Final = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f"
    r"\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff]"
)
"""What must not reach a terminal or a file.

These are the control characters without tab and line break, those that
turn the direction of text, two more line breaks, and half characters.
"""


class Formatter(logging.Formatter):
    """Writes the time, the level, the part and the message.

    A bot logs what people write. So control characters are shown as
    text, and every line after the first one is indented. Nobody can
    fake a record or change the terminal.

    To have the log in the terminal and in a file, call `logs.setup`
    first. After you have added a handler, it does nothing any more, and
    `app.run()` leaves your log as it is.

    Example:
        logs.setup()
        handler = logging.FileHandler("bot.log", encoding="utf-8")
        handler.setFormatter(logs.Formatter())
        logging.getLogger().addHandler(handler)
    """

    def __init__(self, *, color: bool = False) -> None:
        """Chooses the look.

        Args:
            color: Whether to write escape codes for a terminal.
        """
        super().__init__(datefmt=_TIME)
        self._has_colors = color

    @override
    def format(self, record: logging.LogRecord) -> str:
        """Returns the line. A traceback follows on lines of its own."""
        level = f"{record.levelname:<7}"
        name = f"{_clean(_shorten(record.name)):<16}"
        line = " ".join(
            (
                self._paint(self.formatTime(record, self.datefmt), _GREY),
                self._paint(level, _choose_color(record.levelno)),
                self._paint(name, _PINK),
                _clean(record.getMessage()),
            )
        )
        text = "\n".join((line, *map(_clean, self._list_details(record))))
        # A line break can be in the message, and even in the name.
        first, line_break, others = text.partition("\n")
        return first + line_break + textwrap.indent(others, _INDENT)

    def _list_details(self, record: logging.LogRecord) -> list[str]:
        """Returns the traceback and the stack, if there are any.

        `logging` would keep the traceback in the record, where all
        other handlers find it. This leaves the record as it is.
        """
        trace = record.exc_text or ""
        if record.exc_info:
            trace = self.formatException(record.exc_info)
        return [text for text in (trace, record.stack_info) if text]

    def _paint(self, text: str, color: str) -> str:
        """Puts a color around a text, if colors are on."""
        return f"\x1b[{color}m{text}\x1b[0m" if self._has_colors else text


def _choose_color(level: int) -> str:
    """Returns the color of a level, also of one with its own number."""
    return next((color for least, color in _COLORS if level >= least), _GREY)


def _shorten(name: str) -> str:
    """Leaves out the file of a logger of Phobos, but not its part."""
    if not name.startswith("phobos."):
        return name
    return ".".join(name.split(".")[:2])


def _clean(text: str) -> str:
    """Shows control characters as text."""
    return _CONTROLS.sub(_spell, text)


def _spell(found: re.Match[str]) -> str:
    """Writes one character as in the source of a program."""
    return ascii(found[0])[1:-1]
