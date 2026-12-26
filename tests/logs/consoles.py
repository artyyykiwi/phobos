"""Runs small programs, and returns what a person would see of them."""

from collections.abc import Iterator
import contextlib
import errno
import logging
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).parents[2]
CODES = re.compile(r"\x1b\[[0-9;]*m")
"""The only escape codes that Phobos writes."""

ABOUT_COLORS = {
    "ANSICON",
    "FORCE_COLOR",
    "NO_COLOR",
    "PYCHARM_HOSTED",
    "PYTHONIOENCODING",
    "TERM",
    "TERM_PROGRAM",
    "WT_SESSION",
}


class Window:
    """Takes what a program writes, and can do nothing else."""

    def __init__(self) -> None:
        self.text = ""

    def write(self, text: str) -> None:
        self.text += text


@contextlib.contextmanager
def new_program() -> Iterator[logging.Logger]:
    """Gives the root logger as a program finds it, without pytest."""
    root = logging.getLogger()
    handlers, level = root.handlers, root.level
    root.handlers = []
    root.setLevel(logging.WARNING)
    try:
        yield root
    finally:
        root.handlers = handlers
        root.setLevel(level)


def contrast(color: int) -> float:
    """Returns how well one of the 256 colors is readable.

    It is the contrast of WCAG 2, against black or against white. The
    worse one counts. Best is 4.6, because nothing is far from both.
    """
    if color < 232:
        levels = (0, 95, 135, 175, 215, 255)
        color -= 16
        parts = [levels[color // each % 6] / 255 for each in (36, 6, 1)]
    else:
        parts = [(8 + 10 * (color - 232)) / 255] * 3
    red, green, blue = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
        for part in parts
    )
    light = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return min((light + 0.05) / 0.05, 1.05 / (light + 0.05))


def environment(**more: str) -> dict[str, str]:
    """Returns the variables of a plain Linux terminal, and these."""
    kept = {k: v for k, v in os.environ.items() if k not in ABOUT_COLORS}
    paths = os.pathsep.join(str(ROOT / name) for name in ("src", "tests"))
    return kept | {"PYTHONPATH": paths, "TERM": "xterm-256color"} | more


def run_in_pipe(program: str, **more: str) -> str:
    """Runs a program as Docker does, and returns its log."""
    return subprocess.run(
        [sys.executable, "-c", program],
        env=environment(**more),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        timeout=30,
    ).stderr


def run_in_terminal(program: str, **more: str) -> str:
    """Runs a program in a pseudo terminal, and returns the screen.

    The output has to be small, because nobody reads it before the end.
    """
    screen, inside = os.openpty()
    try:
        subprocess.run(
            [sys.executable, "-c", program],
            env=environment(**more),
            check=True,
            stdout=inside,
            stderr=inside,
            timeout=30,
        )
    finally:
        os.close(inside)
        written = read_all(screen)
        os.close(screen)
    return written.decode().replace("\r\n", "\n")


def read_all(screen: int) -> bytes:
    """Reads until the other side of a pseudo terminal is closed."""
    pieces = []
    while True:
        try:
            piece = os.read(screen, 65536)
        except OSError as error:
            if error.errno != errno.EIO:  # This is how Linux ends it.
                raise
            piece = b""
        if not piece:
            return b"".join(pieces)
        pieces.append(piece)
