"""What the comparison found, and how a person reads it."""

import collections
from collections.abc import Iterator, Mapping, Sequence
import enum

import msgspec

from compare_models import shapes


class Problem(enum.Enum):
    """The kinds of mistakes, with the word that the report uses."""

    MISSING = "missing"
    INVENTED = "invented"
    REFUSED = "refused"
    NULL = "null"
    REQUIRED = "required"
    LOST = "lost"
    PLAIN = "plain"
    WRONG_CLASS = "wrong class"
    WRONG_NAME = "wrong name"
    SECRET = "secret"
    UNREAD = "unread"


_MEANINGS = {
    Problem.MISSING: "Discord has it, and the class does not",
    Problem.INVENTED: "the class has it, and Discord does not name it",
    Problem.REFUSED: "what Discord sends does not load",
    Problem.NULL: "Discord may send null, and it does not load",
    Problem.REQUIRED: "Discord may leave it out. Give it a default",
    Problem.LOST: "it loads, and then a part of it is gone",
    Problem.PLAIN: "it loads, but there is a better type for it",
    Problem.WRONG_CLASS: "it loads as a class that stands for something else",
    Problem.WRONG_NAME: "it is there, under the name of something else",
    Problem.SECRET: "a log could show it. Use models.Secret",
    Problem.UNREAD: "only a person can read this type. Check it, and write "
    "the result into the differences",
}


class Finding(msgspec.Struct, frozen=True):
    """One mistake in one field or value of a class."""

    name: str
    """The class, as the file of objects calls it."""

    field: str
    problem: Problem
    words: str
    source: str
    """The address that says it better."""

    echo_of: frozenset[tuple[str, str]] = frozenset()
    """The class and the field below this one that may be the cause.

    A mistake in `User` also breaks every object with a user in it.
    When the cause has its own line, this one is left out.
    """

    @property
    def place(self) -> tuple[str, str]:
        """The class and the field."""
        return self.name, self.field


def without_echoes(findings: Sequence[Finding]) -> list[Finding]:
    """Drops each finding whose cause has its own line.

    Two findings can also name each other as the cause. Then both stay,
    because a mistake must never disappear completely.
    """
    left = list(findings)
    places = {finding.place for finding in left}
    known = {f.place for f in left if not f.echo_of & places}
    while echoes := [f for f in left if f.echo_of & known]:
        known |= {echo.place for echo in echoes}
        left = [finding for finding in left if finding not in echoes]
    return left


class Report(msgspec.Struct, frozen=True):
    """The result of one comparison."""

    findings: tuple[Finding, ...]
    complaints: tuple[str, ...]
    """What is wrong with the file of objects, or with a source."""

    forgotten: tuple[shapes.Thing, ...]
    notes: tuple[str, ...]

    @property
    def is_fine(self) -> bool:
        """Whether nothing is wrong."""
        return not (self.findings or self.complaints or self.forgotten)

    def lines(self) -> Iterator[str]:
        """Writes the report."""
        yield from self._write_findings()
        yield from self._write_forgotten()
        if self.complaints:
            yield f"The file of objects ({len(self.complaints)})"
            yield from (f"  {complaint}" for complaint in self.complaints)
            yield ""
        yield from self.notes
        if self.is_fine:
            yield "Nothing is wrong."
            return
        yield (
            f"Mistakes in classes: {len(self.findings)}. "
            f"Forgotten things: {len(self.forgotten)}. "
            f"Problems in the file of objects: {len(self.complaints)}."
        )

    def _write_findings(self) -> Iterator[str]:
        groups: dict[str, list[Finding]] = collections.defaultdict(list)
        for finding in self.findings:
            groups[finding.name].append(finding)
        for name, group in groups.items():
            yield f"{name} ({len(group)})"
            width = max(len(finding.field) for finding in group)
            for finding in group:
                yield (
                    f"  {finding.field:{width}}  {finding.problem.value:11}  "
                    f"{finding.words}  [{finding.source}]"
                )
            yield ""
        used = {finding.problem for finding in self.findings}
        for problem in Problem:
            if problem in used:
                yield f"{problem.value:>11}: {_MEANINGS[problem]}."
        if used:
            yield ""

    def _write_forgotten(self) -> Iterator[str]:
        """Lists what has no class, one page after the other."""
        if not self.forgotten:
            return
        yield (
            f"Forgotten ({len(self.forgotten)}): no class stands for these, "
            "and no reason is given"
        )
        for page, things in _by_page(self.forgotten).items():
            yield f"  {page} ({sum(map(len, things.values()))})"
            for kind, names in things.items():
                yield f"    {kind}: {'; '.join(names)}"
        yield ""


def _by_page(
    things: Sequence[shapes.Thing],
) -> Mapping[str, Mapping[str, list[str]]]:
    pages: dict[str, dict[str, list[str]]] = {}
    for thing in things:
        page, _, heading = thing.address.partition("#")
        group, _, path = page.partition(":")
        if group == "api":
            page, heading = "the API description, api:", path
        else:
            page = path
        kind = {
            shapes.Structure: "objects",
            shapes.Values: "values",
            shapes.Example: "examples",
            shapes.Unknown: "unknown tables",
        }[type(thing)]
        kinds = pages.setdefault(page, {})
        kinds.setdefault(kind, []).append(heading)
    return pages
