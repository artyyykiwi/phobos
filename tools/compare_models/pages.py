"""Reads the tables and the JSON blocks of one page of documentation."""

from collections.abc import Iterator, Sequence
import re

import msgspec

_HEADING = re.compile(r"^\s*(#{1,6})\s+(.*?)\s*#*\s*$")
_ANCHOR = re.compile(r"<ManualAnchor\s+id=\"([^\"]+)\"")
_FENCE = re.compile(r"^\s*(```+|~~~+)\s*(\w*)")
_LINE_UNDER_COLUMNS = re.compile(r"^(?=.*\|)(?=.*-)[\s|:-]+$")
_LINK = re.compile(r"\[((?:\\.|[^\]\\])*)\]\(([^)\s]*)\)")
_FOOTNOTES = re.compile(r"(\s*(\*+|\[\d+\]))+\s*$")


class Heading(msgspec.Struct, frozen=True):
    """A heading, and the names that a link can use for it."""

    level: int
    path: tuple[str, ...]
    """The titles from the outermost heading down to this one."""

    anchors: frozenset[str]


class Table(msgspec.Struct, frozen=True):
    """A table, exactly as it is written."""

    heading: int
    """The position of the nearest heading above it."""

    path: tuple[str, ...]
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    complaints: tuple[str, ...] = ()


class Block(msgspec.Struct, frozen=True):
    """Text between two fences."""

    path: tuple[str, ...]
    language: str
    text: str


class Page(msgspec.Struct, frozen=True):
    """One page."""

    name: str
    headings: tuple[Heading, ...]
    tables: tuple[Table, ...]
    blocks: tuple[Block, ...]
    complaints: tuple[str, ...] = ()
    """What could not be read, outside the tables."""

    def tables_at(self, anchor: str) -> Iterator[Table]:
        """Returns the tables that a link leads to, nearest first."""
        starts = [
            index
            for index, heading in enumerate(self.headings)
            if anchor in heading.anchors
        ]
        if not starts:
            return
        start = starts[0]
        level = self.headings[start].level
        end = start + 1
        while end < len(self.headings) and self.headings[end].level > level:
            end += 1
        for table in self.tables:
            if start <= table.heading < end:
                yield table


def links(text: str) -> list[tuple[str, str]]:
    """Returns the text and the target of each link."""
    return _LINK.findall(text)


def plain(text: str) -> str:
    """Returns what a reader sees: no links, code marks or slashes."""
    shown = _LINK.sub(r"\1", text)
    return shown.replace("\\", "").replace("`", "").strip()


def without_footnotes(text: str) -> str:
    """Removes marks such as `*` and `[1]` from the end."""
    return _FOOTNOTES.sub("", plain(text))


def read(name: str, text: str) -> Page:
    """Reads one page.

    Args:
        name: The path below `developers`, such as `reference.mdx`.
        text: The page.
    """
    return _Reader(text.splitlines()).read(name)


class _Reader:
    """Walks through the lines of a page once."""

    def __init__(self, lines: Sequence[str]) -> None:
        self._lines = lines
        self._headings = [Heading(level=0, path=(), anchors=frozenset())]
        self._tables: list[Table] = []
        self._blocks: list[Block] = []
        self._complaints: list[str] = []
        self._anchor = ""

    def read(self, name: str) -> Page:
        """Reads everything."""
        position = 0
        while position < len(self._lines):
            position = self._step(position)
        return Page(
            name=name,
            headings=tuple(self._headings),
            tables=tuple(self._tables),
            blocks=tuple(self._blocks),
            complaints=tuple(self._complaints),
        )

    def _step(self, position: int) -> int:
        """Reads what starts here, and returns where to go on."""
        line = self._lines[position]
        if fence := _FENCE.match(line):
            return self._read_block(position, fence[1], fence[2])
        if self._starts_table(position):
            return self._read_table(position)
        if heading := _HEADING.match(line):
            self._add_heading(len(heading[1]), plain(heading[2]))
        elif anchor := _ANCHOR.search(line):
            self._anchor = anchor[1]
        elif line.lstrip().startswith("|"):
            self._complaints.append(
                f"the row {_cells(line)[0]!r} is in no table"
            )
        return position + 1

    def _starts_table(self, position: int) -> bool:
        return (
            "|" in self._lines[position]
            and position + 1 < len(self._lines)
            and bool(_LINE_UNDER_COLUMNS.match(self._lines[position + 1]))
        )

    def _add_heading(self, level: int, title: str) -> None:
        outer = next(
            old for old in reversed(self._headings) if old.level < level
        )
        slug = re.sub(r"[^\w\s-]", "", title.lower()).strip()
        anchors = {re.sub(r"\s+", "-", slug), self._anchor} - {""}
        self._anchor = ""
        self._headings.append(
            Heading(
                level=level,
                path=(*outer.path, title),
                anchors=frozenset(anchors),
            )
        )

    def _read_block(self, position: int, fence: str, language: str) -> int:
        end = position + 1
        while end < len(self._lines):
            if self._lines[end].strip().startswith(fence):
                break
            end += 1
        else:
            self._complaints.append(
                f"the block below {' > '.join(self._headings[-1].path)!r} "
                "never ends"
            )
        self._blocks.append(
            Block(
                path=self._headings[-1].path,
                language=language,
                text="\n".join(self._lines[position + 1 : end]),
            )
        )
        return end + 1

    def _read_table(self, position: int) -> int:
        columns = _cells(self._lines[position])
        rows: list[tuple[str, ...]] = []
        complaints: list[str] = []
        end = position + 2
        while end < len(self._lines) and "|" in self._lines[end]:
            row = _cells(self._lines[end])
            if len(row) == len(columns):
                rows.append(row)
            else:
                complaints.append(
                    f"the row {row[0]!r} has {len(row)} cells, "
                    f"and the table has {len(columns)}"
                )
            end += 1
        self._tables.append(
            Table(
                heading=len(self._headings) - 1,
                path=self._headings[-1].path,
                columns=tuple(plain(column).lower() for column in columns),
                rows=tuple(rows),
                complaints=tuple(complaints),
            )
        )
        return end


def _cells(line: str) -> tuple[str, ...]:
    """Splits a row. A `|` with a slash before it is text."""
    inner = line.strip().removeprefix("|").removesuffix("|")
    return tuple(cell.strip() for cell in re.split(r"(?<!\\)\|", inner))
