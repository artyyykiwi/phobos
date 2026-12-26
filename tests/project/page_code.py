"""Turns the code on the pages into files that can run.

A block with a title is a whole file, and stays as it is. Any other
block is a piece of a program. It gets in front of it what it uses: the
names from `prelude.py`, the imports, and what the blocks above it on
the same page have defined.
"""

import ast
import collections
from collections.abc import Iterator, Mapping
import dataclasses
import inspect
import pathlib
import re
import sys
import textwrap
import typing

from project import pages
from project import prelude

PARTS = {
    path.stem
    for path in pages.ROOT.joinpath("src", "phobos").iterdir()
    if not path.name.startswith(("_", "py."))
}
_TAB = "    "
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_FROM_PRELUDE = {
    name
    for name, value in vars(prelude).items()
    if not name.startswith("_") and not inspect.ismodule(value)
}


@dataclasses.dataclass(frozen=True, kw_only=True)
class Program:
    """A block with everything that it needs."""

    block: pages.Block
    path: pathlib.PurePath
    """Where it lies in the folder of its page."""

    code: str
    added: int
    """How many lines stand in front of the block's own."""

    is_waiting: bool
    """Whether it is a piece with an `await` outside of any function."""

    def find_place(self, line: int) -> str:
        """Returns where on the page this line of the code is."""
        lines = self.block.lines
        if line <= self.added:
            return f"{self.block.place}, before its first line"
        index = min(line - self.added, len(lines)) - 1
        return f"{self.block.page}:{lines[index][0]}"


def build(page: pages.Page) -> list[Program]:
    """Returns all code in Python on a page that can be checked."""
    programs = []
    definitions: dict[str, str] = {}
    used: collections.Counter[str] = collections.Counter()
    for block in page.blocks:
        if block.language != "python" or block.unchecked is not None:
            continue
        # A page can show the same file again, after a change.
        used[block.title] += 1
        if block.title and used[block.title] == 1:
            path = pathlib.PurePath(block.title)
        else:
            path = pathlib.PurePath(f"piece_{block.lines[0][0]}.py")
        header = "" if block.title else _find_header(block.code, definitions)
        code = header + block.code
        is_waiting = not block.title and _is_waiting(code)
        if is_waiting:
            header += "async def main() -> None:\n"
            code = f"async def main() -> None:\n{textwrap.indent(code, _TAB)}"
        programs.append(
            Program(
                block=block,
                path=path,
                code=code,
                added=header.count("\n"),
                is_waiting=is_waiting,
            )
        )
        definitions |= dict(_find_definitions(block.code))
    return programs


def write_for_mypy(programs: list[Program], folder: pathlib.Path) -> None:
    """Writes the code of one page, so that mypy can read every page.

    Many pages have a `bot.py`. So each page becomes a package, and its
    files import each other from there.
    """
    names = {program.path.parts[0].removesuffix(".py") for program in programs}
    ours = "|".join(map(re.escape, names))
    for program in programs:
        path = folder / program.path
        path.parent.mkdir(parents=True, exist_ok=True)
        code = re.sub(
            rf"(?m)^(\s*from )({ours})\b", rf"\1{folder.name}.\2", program.code
        )
        code = re.sub(
            rf"(?m)^(\s*)import ({ours})$",
            rf"\1from {folder.name} import \2",
            code,
        )
        path.write_text(code, encoding="utf-8")


def _is_waiting(code: str) -> bool:
    """Whether there is an `await` outside of any function."""
    try:
        compiled = compile(
            code, "", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
        )
    except SyntaxError:
        return False  # mypy says it better.
    return bool(compiled.co_flags & inspect.CO_COROUTINE)


def _find_header(code: str, definitions: Mapping[str, str]) -> str:
    """Returns the lines that a piece needs in front of it."""
    header: dict[str, None] = {}
    seen: set[str] = set()

    def add(code: str) -> None:
        for name in sorted(_find_missing(code) - seen):
            seen.add(name)
            ours, theirs = _find_import(name), definitions.get(name)
            # A page can say `role = await rest.modify(role.id)`.
            if ours and (theirs is None or name in _find_missing(theirs)):
                header[ours] = None
            if theirs:
                add(theirs)
                header[theirs] = None

    add(code)
    return "".join(header)


def _find_import(name: str) -> str | None:
    """Returns the import that everybody would write for a name."""
    if name in _FROM_PRELUDE:
        return f"from project.prelude import {name}\n"
    if name in PARTS:
        return f"from phobos import {name}\n"
    if name in typing.__all__:
        return f"from typing import {name}\n"
    if name in sys.stdlib_module_names:
        return f"import {name}\n"
    return None


def _find_missing(code: str) -> set[str]:
    """Returns every name that the code reads and does not define."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return set()
    missing: set[str] = set()
    defined: set[str] = set()
    for statement in tree.body:
        used = {
            node.id
            for node in ast.walk(statement)
            if isinstance(node, ast.Name) and not _is_new(node)
        }
        if isinstance(statement, _FUNCTIONS):
            # It has names of its own, and it runs later, when the lines
            # below it have run too.
            used -= {name for one in tree.body for name in _names(one)}
            used -= {
                node.arg if isinstance(node, ast.arg) else node.id
                for node in ast.walk(statement)
                if isinstance(node, ast.arg)
                or (isinstance(node, ast.Name) and _is_new(node))
            }
        missing |= used - defined
        defined.update(_names(statement))
    return missing


def _find_definitions(code: str) -> Iterator[tuple[str, str]]:
    """Yields each name that the code defines, with those lines."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return
    lines = code.splitlines(keepends=True)
    for node in tree.body:
        start = min([node.lineno, *(one.lineno for one in _decorators(node))])
        text = "".join(lines[start - 1 : node.end_lineno])
        for name in _names(node):
            yield name, text


def _decorators(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, _FUNCTIONS):
        return node.decorator_list
    return []


def _names(node: ast.stmt) -> list[str]:
    """Returns the names that one simple statement defines."""
    if isinstance(node, _FUNCTIONS):
        return [node.name]
    if isinstance(node, ast.Import | ast.ImportFrom):
        return [
            (alias.asname or alias.name).split(".")[0] for alias in node.names
        ]
    if not isinstance(node, ast.Assign | ast.AnnAssign | ast.TypeAlias):
        return []  # What a loop or a `with` defines is used inside it.
    return [
        child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and _is_new(child)
    ]


def _is_new(node: ast.Name) -> bool:
    """Whether the name gets a value here."""
    return isinstance(node.ctx, ast.Store)
