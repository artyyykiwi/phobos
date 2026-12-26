"""Collects the log of a bot as `app.run()` would show it."""

from collections.abc import Iterator
import contextlib
import io
import logging
import re

from phobos import logs


class Story:
    """What the terminal of a bot shows, without the times."""

    def __init__(self) -> None:
        self._stream = io.StringIO()
        self.handler = logging.StreamHandler(self._stream)
        self.handler.setFormatter(logs.Formatter())
        # The small Discord is a program of its own, with its own log.
        self.handler.addFilter(
            lambda record: not record.name.startswith("aiohttp.access")
        )

    @property
    def text(self) -> str:
        return self._stream.getvalue()

    def lines(self, *levels: str) -> list[str]:
        """Returns the messages, or only those of some levels."""
        return [
            found[2]
            for found in re.findall(
                r"^[\d-]+ [\d:]+ (\w+) +(\S+) +(.*)$", self.text, re.MULTILINE
            )
            if not levels or found[0] in levels
        ]


@contextlib.contextmanager
def telling(level: str) -> Iterator[Story]:
    """Collects the log at a level, as `app.run()` shows it."""
    story = Story()
    root = logging.getLogger()
    before = root.level
    root.addHandler(story.handler)
    root.setLevel(level)
    try:
        yield story
    finally:
        root.setLevel(before)
        root.removeHandler(story.handler)
