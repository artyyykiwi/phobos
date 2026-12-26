"""Compares every class with everything that Discord says."""

from collections.abc import Collection, Iterator, Sequence
import re

from compare_models import entries as entries_lib
from compare_models import fields
from compare_models import fitting
from compare_models import leftovers
from compare_models import library
from compare_models import objects as objects_lib
from compare_models import report
from compare_models import samples
from compare_models import shapes
from compare_models import values

_STRANGE_TYPE = re.compile(r"type `(.+)` is not|^(\w+) has no JSON form")
_PHOBOS = "phobos"
"""The source of a finding that is not about Discord."""


def compare(
    discord: shapes.Discord,
    objects: objects_lib.Objects,
    only: Collection[str] = (),
) -> report.Report:
    """Compares everything.

    Args:
        discord: The documentation and the API description.
        objects: Which class stands for which object.
        only: The classes to look at. Empty means all of them, and
            only then the report has the forgotten things.
    """
    comparison = _Comparison(discord, objects)
    if only:
        return comparison.look_at(only)
    return comparison.look_at_everything()


class _Comparison:
    """One run of the script."""

    def __init__(
        self, discord: shapes.Discord, objects: objects_lib.Objects
    ) -> None:
        self._objects = objects
        self._entries = entries_lib.Entries(discord, objects)
        self._discord = self._entries.discord
        self._names = {k: name for name, k in self._entries.kinds.items()}
        whole = self._entries.classes_for("docs", "api")
        self._maker = samples.Maker(self._discord, whole)
        self._owners = fitting.Owners(
            whole, self._entries.classes_for("partial_of")
        )
        self._checks: dict[str, fields.Check] = {}
        self._broken: set[str] = set()
        self._excused: list[str] = []

    def look_at_everything(self) -> report.Report:
        """Checks all classes, and then what has no class."""
        findings, old = self._check_all(self._objects.classes)
        left = leftovers.Leftovers(
            self._discord, self._entries.mapped(), self._entries.kinds
        )
        left.skip(self._objects.skipped)
        return report.Report(
            findings=tuple(findings),
            complaints=(
                *self._discord.complaints,
                *self._entries.complaints,
                *old,
                *left.complaints(),
            ),
            forgotten=tuple(left.things),
            notes=tuple(self._notes(self._objects.classes)),
        )

    def look_at(self, only: Collection[str]) -> report.Report:
        """Checks some classes, and nothing else."""
        known = [name for name in self._objects.classes if name in only]
        findings, old = self._check_all(known)
        return report.Report(
            findings=tuple(findings),
            complaints=(
                *self._discord.complaints,
                *self._entries.complaints,
                *old,
                *(
                    f"--only {name}: the file of objects has no such class"
                    for name in only
                    if name not in known
                ),
            ),
            forgotten=(),
            notes=(*self._notes(known), *self._list_hidden(known)),
        )

    def _check_all(
        self, names: Collection[str]
    ) -> tuple[list[report.Finding], list[str]]:
        """Returns the mistakes, and what is wrong with differences.

        It looks at every class, because only an object that contains
        another one can show some mistakes in it.
        """
        found = [
            finding
            for name in self._entries.kinds
            for finding in self._check(name)
            if name in names or finding.name in names
        ]
        # A mistake deep inside can belong to a class nobody asked for.
        rest = [f for f in self._unique(found) if self._is_wanted(f, names)]
        old: list[str] = []
        for name in names:
            rest = self._excuse(name, rest, old)
        return rest, old

    def _is_wanted(
        self, finding: report.Finding, names: Collection[str]
    ) -> bool:
        return (
            finding.name in names
            or finding.name not in self._entries.kinds
            or finding.source == _PHOBOS
        )

    def _check(self, name: str) -> list[report.Finding]:
        """Checks one class."""
        kind = self._entries.kinds[name]
        try:
            if library.is_enum(kind):
                return list(
                    values.check(name, kind, self._entries.lists(name))
                )
            assert library.is_struct(kind)
            check = fields.Check(
                self._entries.subject(name, kind),
                self._maker,
                self._owners,
                self._names,
            )
            found = list(check.findings())
        except (TypeError, NameError, NotImplementedError) as error:
            # msgspec looks at a class only when it needs it.
            self._broken.add(name)
            return list(self._explain(name, str(error)))
        self._checks[name] = check
        return found

    def _explain(self, name: str, error: str) -> Iterator[report.Finding]:
        """Says which field has a type that msgspec cannot use."""
        words = f"msgspec cannot use it: {error}"
        problem = report.Problem.REFUSED
        places = self._find_type(error)
        if not places:
            yield report.Finding(name, "(the class)", problem, words, _PHOBOS)
        for owner, field in places:
            yield report.Finding(owner, field, problem, words, _PHOBOS)

    def _find_type(self, error: str) -> list[tuple[str, str]]:
        """Finds the classes and fields with the type in an error."""
        if not (found := _STRANGE_TYPE.search(error)):
            return []
        strange = library.spell(found[1] or found[2])
        return [
            (name, field)
            for name, kind in self._entries.kinds.items()
            if library.is_struct(kind)
            for field, known in library.fields(kind).items()
            if strange in library.spell(known.type)
        ]

    def _unique(
        self, findings: Sequence[report.Finding]
    ) -> list[report.Finding]:
        """Keeps one finding of each kind, and drops the echoes.

        A mistake in `Guild` is also one in `GuildCreate`, which extends
        it, and in everything that holds a guild. It has one line.
        """
        first: dict[tuple[str, str, report.Problem], report.Finding] = {}
        # A table says more about a field than an example does.
        for finding in sorted(
            findings, key=lambda one: one.source.startswith("examples:")
        ):
            place = (finding.name, finding.field, finding.problem)
            first.setdefault(place, finding)
        return [
            finding
            for finding in report.without_echoes([*first.values()])
            if not any(
                (base, finding.field, finding.problem) in first
                or finding.problem is report.Problem.INVENTED
                for base in self._bases_with(finding)
            )
        ]

    def _bases_with(self, finding: report.Finding) -> Iterator[str]:
        """Returns the classes that this one inherited the field from.

        A missing field has no owner, so then it is all of them.
        """
        kind = self._entries.kinds.get(finding.name)
        for base in kind.__mro__[1:] if kind else ():
            is_theirs = library.is_struct(base) and (
                finding.field in library.fields(base)
            )
            if base in self._names and (
                is_theirs or finding.problem is report.Problem.MISSING
            ):
                yield self._names[base]

    def _excuse(
        self, name: str, findings: list[report.Finding], old: list[str]
    ) -> list[report.Finding]:
        """Removes the known differences, and collects the old ones."""
        for field, reason in self._objects.classes[name].differences.items():
            rest = [f for f in findings if (f.name, f.field) != (name, field)]
            kinds = {f.problem.value for f in findings if f not in rest}
            self._excused.append(
                f"{name}.{field} ({', '.join(sorted(kinds))})"
            )
            if len(rest) == len(findings) and name not in self._broken:
                old.append(
                    f"{name}: the difference {field!r} is no longer needed. "
                    "Remove it"
                )
            elif not reason.strip():
                old.append(f"{name}: the difference {field!r} has no reason")
            findings = rest
        return findings

    def _list_hidden(self, checked: Collection[str]) -> Iterator[str]:
        """Shows what the file of objects hides, maybe too much."""
        if self._excused:
            yield f"Hidden by a difference: {', '.join(self._excused)}."
        checks = [(n, self._checks[n]) for n in checked if n in self._checks]
        for name, check in checks:
            if check.left_out:
                yield (
                    f"Left out on purpose, says partial_of: {name}: "
                    f"{', '.join(check.left_out)}."
                )
        renamed = [
            f"{name}.{attribute} is {json_name!r}"
            for name, check in checks
            for attribute, json_name in check.renamed.items()
        ]
        if renamed:
            yield f"Another name in Python than in JSON: {', '.join(renamed)}."

    def _notes(self, checked: Collection[str]) -> Iterator[str]:
        """Says what was compared, so nothing is left out quietly."""
        things = self._discord.things.values()
        counts = {
            kind: sum(isinstance(thing, kind) for thing in things)
            for kind in (shapes.Structure, shapes.Values, shapes.Example)
        }
        yield (
            f"Classes compared: {len(checked)}. Discord describes "
            f"{counts[shapes.Structure]} objects and "
            f"{counts[shapes.Values]} lists of values, and shows "
            f"{counts[shapes.Example]} examples. "
            f"{len(self._discord.optional)} of these need no class: they "
            "only travel to Discord, or only name other tables."
        )
        reasons = sum(
            len(self._objects.classes[name].differences) for name in checked
        )
        yield (
            f"Differences with a reason: {reasons}. "
            f"Skips with a reason: {len(self._objects.skipped)}."
        )
        unread = [
            f"{name}.{field}"
            for name in checked
            if name in self._checks
            for field in self._checks[name].unread
        ]
        if unread:
            yield (
                "Only one of the two sources says clearly what these are: "
                f"{', '.join(unread)}."
            )
