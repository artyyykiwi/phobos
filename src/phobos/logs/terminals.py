"""Finds out who reads the output of a program."""

import os
import sys
from typing import Final, TextIO

_READY_ON_WINDOWS: Final = frozenset({"ANSICON", "TERM_PROGRAM", "WT_SESSION"})
"""Terminals on Windows that know colors set one of these."""


def is_terminal(stream: TextIO | None) -> bool:
    """Whether a person reads this, and no file or other program.

    Args:
        stream: Such as `sys.stderr`. It is `None` in a program without
            a window. A closed one is no terminal, and neither is an
            object of the program that can only write.
    """
    try:
        return stream is not None and stream.isatty()
    except (AttributeError, ValueError):
        return False


def can_show_colors(stream: TextIO | None) -> bool:
    """Whether escape codes become colors there.

    A person can decide it with `NO_COLOR` or `FORCE_COLOR`, as in many
    other programs. An empty variable counts as a missing one.

    Args:
        stream: Such as `sys.stderr`.
    """
    variables = os.environ
    if variables.get("NO_COLOR") or variables.get("TERM") == "dumb":
        return False
    # The window of PyCharm is no terminal, but it shows colors.
    if variables.get("FORCE_COLOR") or variables.get("PYCHARM_HOSTED"):
        return True
    has_codes = sys.platform != "win32" or any(
        name in variables for name in _READY_ON_WINDOWS
    )
    return has_codes and is_terminal(stream)
