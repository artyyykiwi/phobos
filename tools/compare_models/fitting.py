"""Checks that each value became the class that stands for it.

Nearly every field of a model has a default, so almost any object loads
as almost any class. Loading alone proves nothing about nested objects.
"""

from collections.abc import Iterable, Iterator, Mapping
import datetime
import enum

import msgspec

from compare_models import arrival
from compare_models import library
from compare_models import report
from compare_models import samples
from compare_models import shapes
from phobos import models
from phobos import permissions

type _Verdict = tuple[report.Problem, str]
"""What is wrong, and what Discord sends."""


class Owners:
    """Knows which classes stand for each address."""

    def __init__(
        self,
        whole: Mapping[str, tuple[type, ...]],
        partial: Mapping[str, tuple[type, ...]],
    ) -> None:
        """Remembers the classes.

        Args:
            whole: The classes for each object or list of values.
            partial: The classes that hold only a part of an object.
        """
        self._whole = whole
        self._partial = partial

    def of(self, shape: shapes.Shape) -> tuple[type, ...]:
        """Returns the classes that are right here, or nothing."""
        if not isinstance(shape, shapes.Choice | shapes.Reference):
            return ()
        found = self._whole.get(shape.address, ())
        if isinstance(shape, shapes.Reference) and shape.is_partial:
            found += self._partial.get(shape.address, ())
        return found

    def is_exact(self, shape: shapes.Shape) -> bool:
        """Checks whether every part of a shape has a type in Phobos."""
        match shape:
            case shapes.Plain(kind):
                return kind is not shapes.Kind.ANYTHING
            case shapes.Reference():
                return bool(self.of(shape))
            case shapes.Many(item):
                return self.is_exact(item)
            case shapes.Table(value):
                return self.is_exact(value)
            case shapes.OneOf(options):
                return all(map(self.is_exact, options))
            case _:
                return not isinstance(shape, shapes.Unread)

    def below(self, shape: shapes.Shape) -> Iterator[type]:
        """Returns the classes for everything inside a shape."""
        match shape:
            case shapes.Reference():
                yield from self.of(shape)
            case shapes.Many(item):
                yield from self.below(item)
            case shapes.Table(value):
                yield from self.below(value)
            case shapes.OneOf(options):
                for option in options:
                    yield from self.below(option)
            case _:
                return


class Misfit(msgspec.Struct, frozen=True):
    """A value of the wrong type."""

    kind: type
    """The class with the field."""

    field: str
    problem: report.Problem
    words: str
    source: str = ""
    """The object inside that has the field, if it is another one."""


class Judge:
    """Compares the types in a sample with those in an attribute."""

    def __init__(self, owners: Owners) -> None:
        """Remembers which class belongs where."""
        self._owners = owners

    def misfits(
        self,
        sample: samples.Sample,
        attribute: object,
        kind: type,
        field: str,
    ) -> Iterator[Misfit]:
        """Finds values that became the wrong type.

        Args:
            sample: What went in.
            attribute: What the class made of it.
            kind: The class that has the attribute.
            field: The name of the field in JSON.
        """
        if attribute is None:
            return
        if verdict := self._judge(sample.shape, attribute):
            problem, wanted = verdict
            words = f"Discord: {wanted}. Phobos: {type(attribute).__name__}"
            yield Misfit(kind, field, problem, words)
            return
        parts = dict(sample.parts)
        inside: Iterable[tuple[str | int, object]] = ()
        if library.is_sequence(attribute):
            inside = enumerate(attribute)
        elif library.is_table(attribute):
            inside = ((arrival.key(k), one) for k, one in attribute.items())
        elif isinstance(sample.shape, shapes.Reference):
            yield from self._look_inside(sample, attribute)
        for name, one in inside:
            if part := parts.get(name):
                yield from self.misfits(part, one, kind, field)

    def _judge(
        self, shape: shapes.Shape, attribute: object
    ) -> _Verdict | None:
        """Judges the outermost type, and nothing inside it."""
        match shape:
            case shapes.Fixed():
                return self._judge_plain(shapes.Kind.INTEGER, attribute)
            case shapes.Plain(kind):
                return self._judge_plain(kind, attribute)
            case shapes.Choice() | shapes.Reference():
                return self._judge_class(shape, attribute)
            case shapes.Table(_, key) if key is not None:
                return self._judge_keys(key, attribute)
            case _:
                return None

    def _look_inside(
        self, sample: samples.Sample, attribute: object
    ) -> Iterator[Misfit]:
        """Judges an object that no other check looks at.

        This can be a schema that is skipped. The class may still lose
        what only this schema has.
        """
        if type(attribute) in self._owners.of(sample.shape):
            return
        if not isinstance(attribute, msgspec.Struct):
            return
        assert isinstance(sample.shape, shapes.Reference)
        kind = type(attribute)
        known = library.fields(kind)
        for name, part in sample.parts:
            if inner := known.get(str(name)):
                value = getattr(attribute, inner.name)
                yield from self.misfits(part, value, kind, str(name))
            elif name != library.tag(kind):
                yield Misfit(
                    kind,
                    str(name),
                    report.Problem.MISSING,
                    f"Discord sends {shapes.show(part.value)}",
                    source=sample.shape.address,
                )

    def _judge_class(
        self, shape: shapes.Choice | shapes.Reference, attribute: object
    ) -> _Verdict | None:
        right = self._owners.of(shape)
        if not right or type(attribute) in right:
            return None
        names = " or ".join(sorted(kind.__name__ for kind in right))
        is_plain = isinstance(shape, shapes.Choice) and not isinstance(
            attribute, enum.Enum
        )
        problem = (
            report.Problem.PLAIN if is_plain else report.Problem.WRONG_CLASS
        )
        return problem, f"{names} ({shape.address})"

    def _judge_keys(
        self, shape: shapes.Shape, table: object
    ) -> _Verdict | None:
        for name in table if library.is_table(table) else ():
            if verdict := self._judge(shape, name):
                problem, wanted = verdict
                return problem, (
                    f"{wanted} as the key, not {type(name).__name__}"
                )
        return None

    def _judge_plain(
        self, kind: shapes.Kind, attribute: object
    ) -> _Verdict | None:
        """Names the type that a simple value should have."""
        is_id = isinstance(attribute, models.Snowflake)
        is_time = isinstance(attribute, datetime.datetime)
        is_float = isinstance(attribute, float)
        is_permissions = isinstance(attribute, permissions.Permissions)
        wanted = None
        match kind:
            case shapes.Kind.ID if not is_id:
                wanted = "Snowflake"
            case shapes.Kind.TIME if not is_time:
                wanted = "datetime"
            case shapes.Kind.INTEGER if is_id or is_time or is_float:
                wanted = "int"
            case shapes.Kind.NUMBER if is_id or is_time:
                wanted = "float"
            case shapes.Kind.SECONDS if is_id or is_float:
                wanted = "a date in seconds"
            case shapes.Kind.PERMISSIONS if not is_permissions:
                wanted = "permissions.Permissions"
            case _:
                pass
        return (report.Problem.PLAIN, wanted) if wanted else None
