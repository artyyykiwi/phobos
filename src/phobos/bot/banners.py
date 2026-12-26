"""The picture that people see when they start a bot."""

import contextlib
import itertools
import os
import platform
import sys
from typing import Final, TextIO, override

import phobos
from phobos import logs

_MOON: Final = r"""
       :-=++**#
    ..:==+*##%%%%%@
  ...:::-=###%%@@@@@@
...-**=:...=@%%@@@@@@
...@@%#=:...#%%%@@@@@
...-#%#+-:.-####%@@@%
 .....--::=+-+*=.=%%#
  ......:-==-*@%=:#*
    .....::----===+
      .......::-
""".strip("\n").splitlines()
"""Phobos is a moon of Mars. The light comes from the right."""

_LEFT: Final = "  "
"""The space before each line."""

_FACTS_AT: Final = 26
"""Where the facts start, counted from the left side of the moon."""

# These two are for words. A terminal has a green that fits its own
# background, and this grey is readable on black and on white.
_GREEN: Final = "32"
_GREY: Final = "38;5;244"

_EDGE: Final = "38;5;176"
"""The pink on the right side of the moon."""

_COLORS: Final = {
    letter: f"38;5;{color}"
    for letters, color in (
        (".:", 23),
        ("-=", 29),
        ("+*", 36),
        ("#%", 78),
        ("@", 194),
    )
    for letter in letters
}
"""The color of each letter in the moon, from the dark ones on."""


def show() -> None:
    """Shows the banner, if a person looks at a terminal.

    In a file, in Docker or under systemd, it would only be noise. In a
    terminal that is too narrow, the moon would break into pieces.
    """
    stream = sys.stderr  # As the log, so what a bot prints stays clean.
    if not logs.is_terminal(stream):
        return
    banner = Banner(color=logs.can_show_colors(stream))
    if _find_width(stream) < banner.width:
        return
    # A terminal that breaks is no reason to stop a bot.
    with contextlib.suppress(OSError, ValueError):
        stream.write(f"\n{banner}\n\n")
        stream.flush()


class Banner:
    """The moon with some facts beside it, as text.

    People post pictures of it. So it shows no path, and no name of a
    person or a computer.
    """

    def __init__(self, *, color: bool = False) -> None:
        """Chooses the look.

        Args:
            color: Whether to use the 256 colors of a terminal.
        """
        self._has_colors = color

    @property
    def width(self) -> int:
        """How many columns it needs. Codes for colors take none."""
        return max(len(line) for line in str(Banner()).splitlines())

    @override
    def __str__(self) -> str:
        """Returns all lines. None ends with a line break."""
        rows = itertools.zip_longest(_MOON, self._list_facts(), fillvalue="")
        return "\n".join(self._write_row(moon, fact) for moon, fact in rows)

    def _write_row(self, moon: str, fact: str) -> str:
        """Puts a fact beside one line of the moon."""
        space = " " * (_FACTS_AT - len(moon)) if fact else ""
        return f"{_LEFT}{self._paint_moon(moon)}{space}{fact}"

    def _list_facts(self) -> list[str]:
        """Returns what stands beside the moon, line by line."""
        facts = {
            "python": platform.python_version(),
            "system": f"{platform.system()} {platform.machine()}",
            "docs": "artyyykiwi.github.io/phobos",
            "code": "github.com/artyyykiwi/phobos",
        }
        return [
            "",
            "",
            self._paint(f"phobos {phobos.__version__}", _GREEN),
            "an async discord framework for python",
            "",
            *(
                self._paint(f"{label:<9}", _GREY) + value
                for label, value in facts.items()
            ),
        ]

    def _paint_moon(self, line: str) -> str:
        """Paints each letter by its kind, and the edge on the right."""
        body, edge = line[:-1], line[-1:]
        pieces = [
            self._paint("".join(letters), color)
            for color, letters in itertools.groupby(body, _COLORS.get)
        ]
        return "".join(pieces) + self._paint(edge, _EDGE)

    def _paint(self, text: str, color: str | None) -> str:
        """Puts a color around a text, if there are colors."""
        if color is None or not self._has_colors:
            return text
        return f"\x1b[{color}m{text}\x1b[0m"


def _find_width(stream: TextIO) -> int:
    """Returns the columns of a terminal, or 80 if it does not say."""
    try:
        return os.get_terminal_size(stream.fileno()).columns or 80
    except (AttributeError, OSError, ValueError):
        return 80
