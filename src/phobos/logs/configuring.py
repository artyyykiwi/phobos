"""Sets up the log of a whole program."""

import contextlib
import logging
from typing import TextIO, override

from phobos.logs import formatting
from phobos.logs import terminals


def setup(level: int | str = "INFO", *, color: bool | None = None) -> None:
    """Shows the log of the program, also that of other libraries.

    Only a program may call this, never a library. `app.run()` does it
    by itself. If the root logger or the one of `phobos` has a handler
    already, this changes nothing. So a second call does nothing either,
    and a handler of your own, such as one for a file, comes after it.

    The log goes to `sys.stderr`, which keeps it apart from what the
    program prints.

    Args:
        level: What to show: `DEBUG`, `INFO`, `WARNING`, `ERROR` or
            `CRITICAL`, and everything that is worse. A number from
            `logging` works too.
        color: Whether to use colors. Without it, they are there if the
            terminal can show them.

    Raises:
        ValueError: There is no such level.
    """
    number = _find_level(level)
    # This looks at the root logger too.
    if logging.getLogger("phobos").hasHandlers():
        return
    handler = _Handler()
    if color is None:
        color = terminals.can_show_colors(handler.stream)
    handler.setFormatter(formatting.Formatter(color=color))
    # This looks again and adds the handler in one step, so two threads
    # cannot both do it.
    logging.basicConfig(level=number, handlers=[handler])


class _Handler(logging.StreamHandler[TextIO]):
    """Writes to `sys.stderr`, and never stops the program."""

    @override
    def handleError(self, record: logging.LogRecord) -> None:
        """Shows what went wrong, if there is still a place for it."""
        # `logging` writes that to `sys.stderr` too. If the program has
        # closed it, the next line of the log would end the program.
        with contextlib.suppress(ValueError):
            super().handleError(record)


def _find_level(level: int | str) -> int:
    """Returns the number of a level.

    Raises:
        ValueError: There is no such level. `False` is none either,
            because as a number it would show everything.
    """
    number: object = level
    if isinstance(level, str):
        number = logging.getLevelNamesMapping().get(level.upper())
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError(
            f"{level!r} is no level for the log. Write DEBUG, INFO, WARNING, "
            "ERROR or CRITICAL."
        )
    return number
