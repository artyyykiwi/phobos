"""Turns the pages of Discord's documentation into objects and lists."""

import collections
from collections.abc import Sequence
import json
import pathlib
import re

from compare_models import pages
from compare_models import shapes
from compare_models import wording

_FOLDERS = ("resources", "components", "interactions", "events", "topics")
_FIELD_COLUMNS = {"field", "param", "parameter"}
_VALUE_COLUMNS = ("value", "integer", "id", "code", "opcode", "type", "key")
_NAME_COLUMNS = (
    "name",
    "flag",
    "type",
    "level",
    "mode",
    "key",
    "event",
    "permission",
    "event type",
    "action type",
    "trigger type",
    "preset type",
    "role name",
    "language name",
)
_TEXT_COLUMNS = {"type", "status", "feature", "locale", "enum", "name"}
"""First columns that hold the values themselves, as text."""

_AFTER_TEXT = {"description", "language name"}
"""What follows such a column. Other tables only explain something."""

_LINK_COLUMNS = {
    "available components",
    "available component",
    "component",
    "interaction data",
}
_OUTGOING = re.compile(r"(Params|Parameters)( \(.*\))?$")
_BITS = re.compile(r"1\s*<<\s*(\d+)")
_NUMBER = re.compile(r"-?\d+|0x[0-9a-fA-F]+")
_WORD = re.compile(r"[\w.:/@-]+")
_COMMENT = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', re.DOTALL)
_LAST_COMMA = re.compile(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])')


def read(folder: pathlib.Path) -> shapes.Discord:
    """Reads all pages about objects.

    Args:
        folder: A clone of `discord-api-docs`.

    Raises:
        FileNotFoundError: This is another folder.
    """
    root = folder / "developers"
    files = [*root.glob("reference.mdx")]
    for name in _FOLDERS:
        files += sorted((root / name).rglob("*.mdx"))
    if not files:
        raise FileNotFoundError(
            f"{root} has no pages. Clone discord-api-docs and pass the clone."
        )
    return _Documentation(
        [
            pages.read(file.relative_to(root).as_posix(), file.read_text())
            for file in files
        ]
    ).discord()


class _Documentation:
    """All pages together, because links lead from one to another."""

    def __init__(self, read_pages: Sequence[pages.Page]) -> None:
        self._pages = {page.name: page for page in read_pages}
        self._addresses: dict[int, str] = {}
        self._names: dict[str, tuple[str, ...]] = {}
        self._titles = {
            heading.path[-1].lower(): (page, f"#{anchor}")
            for page in read_pages
            for heading in page.headings
            for anchor in heading.anchors
        }
        for page in read_pages:
            self._add(f"docs:{page.name}#", page.tables)
            self._add(f"examples:{page.name}#", _examples(page))

    def _add(
        self, start: str, items: Sequence[pages.Table | pages.Block]
    ) -> None:
        """Gives every table or example of a page its address."""
        shortest, names = _addresses([item.path for item in items])
        for item, address in zip(items, shortest, strict=True):
            self._addresses[id(item)] = start + address
        for name, positions in names.items():
            self._names[start + name] = tuple(
                self._addresses[id(items[position])] for position in positions
            )

    def discord(self) -> shapes.Discord:
        """Reads everything."""
        things: list[shapes.Thing] = []
        optional: set[str] = set()
        complaints: list[str] = []
        for page in self._pages.values():
            complaints += [f"docs:{page.name}: {c}" for c in page.complaints]
            for table in page.tables:
                address = self._addresses[id(table)]
                things.append(self._read_table(address, page, table))
                complaints += [f"{address}: {c}" for c in table.complaints]
                if _is_outgoing(table) or _link_column(table) is not None:
                    optional.add(address)
            for block in _examples(page):
                things.append(_read_example(self._addresses[id(block)], block))
        return shapes.Discord(
            things={thing.address: thing for thing in things},
            names=self._names,
            optional=frozenset(optional),
            complaints=tuple(complaints),
        )

    def _read_table(
        self, address: str, page: pages.Page, table: pages.Table
    ) -> shapes.Thing:
        if _has_fields(table):
            return self._read_fields(address, page, table)
        if values := _read_values(address, table):
            return values
        return shapes.Unknown(address, " | ".join(table.columns))

    def _read_fields(
        self, address: str, page: pages.Page, table: pages.Table
    ) -> shapes.Structure:
        def find(link: str) -> shapes.Shape | None:
            return self._follow(link, page)

        kind = table.columns.index("type")
        fields: list[shapes.Field] = []
        for row in table.rows:
            name = pages.without_footnotes(row[0])
            is_optional = name.endswith("?")
            name = name.removesuffix("?").strip()
            words = pages.plain(row[kind])
            shape = wording.read(
                name, row[kind].lstrip("?"), _description(table, row), find
            )
            fields.append(
                shapes.Field(
                    name=name,
                    shape=shape,
                    source=address,
                    words=words,
                    is_optional=is_optional,
                    is_nullable=words.startswith("?"),
                )
            )
        return shapes.Structure(address, tuple(fields))

    def _follow(self, link: str, page: pages.Page) -> shapes.Shape | None:
        """Finds the object or the list that a link leads to.

        Args:
            link: The target, or only the title of a heading.
            page: Where the link is written.
        """
        if link in self._titles:
            page, link = self._titles[link]
        path, _, anchor = link.partition("#")
        if path:
            name = path.removeprefix("/developers/")
            page = self._pages.get(f"{name}.mdx", _NO_PAGE)
        tables = list(page.tables_at(anchor))
        if not tables:
            return None
        first = tables[0]
        is_direct = anchor in page.headings[first.heading].anchors
        is_list = _link_column(first) is None and _read_values("", first)
        if is_direct and is_list:
            return shapes.Choice(self._addresses[id(first)])
        if options := self._read_options(page, first):
            return options
        for table in tables:
            if _has_fields(table) and not _is_outgoing(table):
                return shapes.Reference(self._addresses[id(table)])
        return None

    def _read_options(
        self, page: pages.Page, table: pages.Table
    ) -> shapes.Shape | None:
        """Reads a table where each row leads to one possible object."""
        column = _link_column(table)
        if column is None and "name" in table.columns:
            column = table.columns.index("name")
        if column is None:
            return None
        options: dict[shapes.Shape, None] = {}
        for row in table.rows:
            for text, target in pages.links(row[column]):
                shape = self._follow(target, page)
                options[shape or shapes.Unread(pages.plain(text))] = None
        return shapes.OneOf(tuple(options)) if options else None


_NO_PAGE = pages.Page(name="", headings=(), tables=(), blocks=())


def _addresses(
    paths: Sequence[tuple[str, ...]],
) -> tuple[list[str], dict[str, list[int]]]:
    """Names things by the headings above them.

    Returns:
        The shortest clear name of each thing, and the positions of the
        things that every possible name could mean. Two things below
        one heading get a number: `Examples (1)`.
    """
    names: dict[str, list[int]] = collections.defaultdict(list)
    for position, path in enumerate(paths):
        for length in range(1, len(path) + 1):
            names[" > ".join(path[-length:])].append(position)
    shortest: list[str] = []
    for position, path in enumerate(paths):
        name = " > ".join(path)
        for length in range(1, len(path) + 1):
            short = " > ".join(path[-length:])
            if {paths[other] for other in names[short]} == {path}:
                name = short
                break
        same = names.get(name, [position])
        if len(same) > 1:
            name = f"{name} ({same.index(position) + 1})"
        shortest.append(name)
    for position, name in enumerate(shortest):
        names[name] = [position]
    return shortest, dict(names)


def _has_fields(table: pages.Table) -> bool:
    return table.columns[0] in _FIELD_COLUMNS and "type" in table.columns


def _is_outgoing(table: pages.Table) -> bool:
    """Whether this only describes what a bot sends."""
    return bool(table.path and _OUTGOING.search(table.path[-1]))


def _link_column(table: pages.Table) -> int | None:
    """Finds the column that only leads to other objects."""
    if table.columns == ("opcode", "type"):
        return 1
    for position, column in enumerate(table.columns):
        if column in _LINK_COLUMNS:
            return position
    return None


def _description(table: pages.Table, row: Sequence[str]) -> str:
    if "description" in table.columns:
        return row[table.columns.index("description")]
    return ""


def _read_values(address: str, table: pages.Table) -> shapes.Values | None:
    """Reads a list of values, whichever way its columns are named."""
    if not table.rows or _has_fields(table):
        return None
    for column in _VALUE_COLUMNS:
        if column in table.columns:
            position = table.columns.index(column)
            cells = [row[position] for row in table.rows]
            numbers = [_number(cell) for cell in cells]
            known = [number for number in numbers if number is not None]
            if len(known) == len(cells):
                return _values(address, table, position, known)
    return _read_texts(address, table)


def _read_texts(address: str, table: pages.Table) -> shapes.Values | None:
    """Reads a list of values that are text."""
    position = 0
    for column in ("value", "key"):
        if column in table.columns:
            position = table.columns.index(column)
            break
    else:
        if table.columns[0] not in _TEXT_COLUMNS:
            return None
        if not _AFTER_TEXT.intersection(table.columns[1:2]):
            return None
    texts = [
        pages.without_footnotes(row[position]).strip("\"'")
        for row in table.rows
    ]
    if not all(_WORD.fullmatch(text) for text in texts if text):
        return None
    return _values(address, table, position, texts)


def _values(
    address: str,
    table: pages.Table,
    position: int,
    values: Sequence[int | str],
) -> shapes.Values:
    named = [
        other
        for other, column in enumerate(table.columns)
        if other != position and column in _NAME_COLUMNS
    ]
    return shapes.Values(
        address=address,
        rows=tuple(
            shapes.Value(
                value=value,
                name=shapes.constant(pages.without_footnotes(row[named[0]]))
                if named
                else None,
            )
            for value, row in zip(values, table.rows, strict=True)
        ),
        are_bits=any(_BITS.search(row[position]) for row in table.rows),
    )


def _number(cell: str) -> int | None:
    text = pages.without_footnotes(cell)
    if bit := _BITS.search(text):
        return 1 << int(bit[1])
    if not _NUMBER.fullmatch(text):
        return None
    return int(text, 16) if text.startswith("0x") else int(text)


def _examples(page: pages.Page) -> list[pages.Block]:
    """Returns the blocks of JSON, also when nobody says it is JSON."""
    return [
        block
        for block in page.blocks
        if block.language in {"json", "jsonc"}
        or (not block.language and block.text.lstrip().startswith(("{", "[")))
    ]


def _read_example(address: str, block: pages.Block) -> shapes.Example:
    """Reads JSON that may have comments, and a comma too many."""
    text = _COMMENT.sub(lambda found: found[1] or "", block.text)
    text = _LAST_COMMA.sub(lambda found: found[1] or "", text)
    try:
        return shapes.Example(address, json.loads(text))
    except json.JSONDecodeError:
        return shapes.Example(address, None, is_broken=True)
