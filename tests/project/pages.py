"""Reads the pages of the website in docs/, so that tests can check them."""

from collections.abc import Iterator
import dataclasses
import functools
import itertools
import pathlib
import re

ROOT = pathlib.Path(__file__).parents[2]
DOCS = ROOT / "docs"

_FENCE = re.compile(r"(?P<indent> *)```(?P<language>\w*)(?P<settings>.*)")
_TITLE = re.compile(r'title="([^"]*)"')
_UNCHECKED = re.compile(r"\s*<!-- unchecked:(.*)-->\s*")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# A path can end with the first and the last line: examples/ping.py:7:21
_INCLUDE = re.compile(
    r'(?P<indent> *)--8<-- "'
    r'(?P<path>[^":]+)(?::(?P<start>\d*))?(?::(?P<end>\d*))?"'
)


@dataclasses.dataclass(frozen=True, kw_only=True)
class Block:
    """Code on a page, between two lines of three backticks."""

    page: str
    language: str
    title: str
    """A block with a title is a whole file, and this is its name."""

    lines: tuple[tuple[int, str], ...]
    """Each line of code, and on which line of the page it is."""

    unchecked: str | None
    """Why nobody can check it, or None if the tests do."""

    @property
    def code(self) -> str:
        return "".join(f"{text}\n" for _, text in self.lines)

    @property
    def place(self) -> str:
        return f"{self.page}:{self.lines[0][0] if self.lines else '?'}"


@dataclasses.dataclass(frozen=True)
class Page:
    """One file of the website."""

    name: str
    """Its path in docs/, such as `tutorial/first-bot.md`."""

    text: str

    @property
    def blocks(self) -> list[Block]:
        return [piece for piece in self._split() if isinstance(piece, Block)]

    @property
    def prose(self) -> str:
        """Everything that is neither code nor a comment."""
        lines = [piece for piece in self._split() if isinstance(piece, str)]
        return _COMMENT.sub("", "\n".join(lines))

    def _split(self) -> list[Block | str]:
        """Returns the page in pieces: a block, or a line of text."""
        pieces: list[Block | str] = []
        above = ""  # The last line that was not empty.
        numbered = _expand(self.text)
        for _, line in numbered:
            fence = _FENCE.fullmatch(line)
            if fence is None:
                pieces.append(line)
                above = line if line.strip() else above
                continue
            is_code = functools.partial(_is_code, f"{fence['indent']}```")
            body = itertools.takewhile(is_code, numbered)
            title = _TITLE.search(fence["settings"])
            reason = _UNCHECKED.fullmatch(above)
            pieces.append(
                Block(
                    page=self.name,
                    language=fence["language"],
                    title=title[1] if title else "",
                    lines=tuple(
                        (number, line[len(fence["indent"]) :])
                        for number, line in body
                    ),
                    unchecked=reason[1].strip() if reason else None,
                )
            )
            above = ""
        return pieces


def _is_code(end: str, numbered: tuple[int, str]) -> bool:
    return numbered[1] != end


def _expand(text: str) -> Iterator[tuple[int, str]]:
    """Yields the lines with their numbers, also those of other files.

    `--8<-- "install.md"` includes a file. In code, the path stands alone
    between two lines of `--8<--`, because `ruff format` would read the
    short form as a comparison.
    """
    is_listing = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip() == "--8<--":
            is_listing = not is_listing
            continue
        path = line.strip()
        include = _INCLUDE.fullmatch(
            line.replace(path, f'--8<-- "{path}"') if is_listing else line
        )
        if include is None:
            yield number, line
            continue
        file = ROOT / include["path"]
        if not file.exists():
            file = DOCS / "templates" / "snippets" / include["path"]
        start, end = int(include["start"] or 1), int(include["end"] or 0)
        lines = file.read_text(encoding="utf-8").splitlines()
        for included in lines[start - 1 : end or None]:
            yield number, include["indent"] + included


def read_all() -> list[Page]:
    """Returns every page, but not the templates that build them."""
    return [
        Page(
            path.relative_to(DOCS).as_posix(), path.read_text(encoding="utf-8")
        )
        for path in sorted(DOCS.rglob("*.md"))
        if "templates" not in path.relative_to(DOCS).parts
    ]
