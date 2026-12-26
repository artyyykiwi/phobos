"""Checks one class with fields against everything it stands for."""

from collections.abc import Iterator, Mapping, Sequence
import re

import msgspec

from compare_models import arrival
from compare_models import fitting
from compare_models import library
from compare_models import pictures
from compare_models import report
from compare_models import samples
from compare_models import shapes
from phobos import errors
from phobos import models

type Json = shapes.Json
type _Findings = Iterator[report.Finding]

_SECRET = re.compile(r"(^|_)(token|secret)s?$")
_ERROR = re.compile(r": (?P<words>.*?)(?: - at `\$(?P<path>.*)`)?$", re.DOTALL)
_VAGUE = re.compile(r"\b(Any|object|Raw)\b")
_ABSENT = re.compile(r"missing required field `(\w+)`")
_FROM_TOMORROW: dict[str, Json] = {"field_from_tomorrow": {"some": ["data"]}}
_TEXT = shapes.Plain(shapes.Kind.TEXT)
_ANYTHING: tuple[Json, ...] = (
    "1",
    1,
    [],
    {},
    {"id": "1"},
    "2026-12-26T10:20:30+00:00",
    None,
)
"""One of these fits nearly every type."""


class Check:
    """Loads samples into one class, one field at a time.

    One field at a time, because msgspec stops at the first mistake.
    """

    def __init__(
        self,
        subject: pictures.Subject,
        maker: samples.Maker,
        owners: fitting.Owners,
        names: Mapping[type, str],
    ) -> None:
        """Prepares the check.

        Args:
            subject: The class.
            maker: Makes the samples.
            owners: The classes that nested objects should have.
            names: The classes in the file of objects.
        """
        self._subject = subject
        self._maker = maker
        self._owners = owners
        self._names = names
        self._pictures = pictures.draw(subject)
        self._known = library.fields(subject.kind)
        self._tag = library.tag(subject.kind)
        self.renamed = library.renamed(subject.kind)
        """The attributes with another name than their JSON."""

        self.unread: list[str] = []
        """Fields that only one of the two sources explains."""

        self.left_out: list[str] = []
        """Fields that a class with a part of an object lacks."""

    def findings(self) -> _Findings:
        """Finds everything that is wrong, some of it twice."""
        yield from self._compare_names()
        yield from self._find_unread()
        for picture in self._pictures:
            yield from self._check(picture)
        for example in self._subject.examples:
            yield from self._load_example(example)

    def _finding(
        self,
        field: str,
        problem: report.Problem,
        words: str,
        source: str,
    ) -> report.Finding:
        return report.Finding(
            self._subject.name, field, problem, words, source
        )

    def _ours(self, name: str) -> str:
        """Says what the class has."""
        field = self._known.get(name)
        return library.spell(field.type) if field else "nothing"

    def _compare_names(self) -> _Findings:
        """Finds fields that only one side has."""
        theirs: set[str] = set()
        for picture in self._pictures:
            for field in picture.fields:
                theirs.add(field.name)
                if self._has(field.name):
                    continue
                if picture.is_partial:
                    self.left_out.append(field.name)
                    continue
                yield self._finding(
                    field.name,
                    report.Problem.MISSING,
                    f"Discord: {_describe(field)}",
                    field.source,
                )
        source = self._pictures[0].source if self._pictures else "examples"
        for name in [n for n in self._known if n not in theirs]:
            yield self._finding(
                name,
                report.Problem.INVENTED,
                f"Phobos: {self._ours(name)}",
                source,
            )
        for name, ours in self._known.items():
            plain = ours.name.strip("_")
            if plain != name.strip("_") and plain in theirs:
                yield self._finding(
                    name,
                    report.Problem.WRONG_NAME,
                    f"it is in the attribute {ours.name}, and Discord has "
                    f"another field called {plain}",
                    source,
                )

    def _has(self, name: str) -> bool:
        return name in self._known or name == self._tag

    def _find_unread(self) -> _Findings:
        """Finds types that no source describes clearly."""
        fields = [f for p in self._pictures for f in p.fields]
        for field in fields:
            if not (words := _unread_words(field.shape)):
                continue
            if not self._has(field.name):
                continue
            if any(
                other.name == field.name and not _unread_words(other.shape)
                for other in fields
            ):
                if field.name not in self.unread:
                    self.unread.append(field.name)
                continue
            yield self._finding(
                field.name,
                report.Problem.UNREAD,
                f"Discord: {words!r}. Phobos: {self._ours(field.name)}",
                field.source,
            )

    def _check(self, picture: pictures.Picture) -> _Findings:
        """Tries every field of one picture."""
        yield from self._require(picture)
        base = self._base(picture)
        good: list[shapes.Field] = []
        for field in picture.fields:
            if self._has(field.name):
                found = list(self._check_field(base, field))
                yield from found
                if not found:
                    good.append(field)
        yield from self._check_together(base, good, picture.source)

    def _require(self, picture: pictures.Picture) -> _Findings:
        """Finds required fields that this form of the object lacks."""
        if picture.is_partial:
            return
        theirs = {f.name for f in picture.fields} | self._added()
        elsewhere = {f.name for p in self._pictures for f in p.fields}
        for name, field in self._known.items():
            if field.required and name in elsewhere - theirs:
                yield self._finding(
                    name,
                    report.Problem.REQUIRED,
                    f"{picture.source} has no such field",
                    picture.source,
                )

    def _added(self) -> set[str]:
        """Returns the fields that a table adds to every form."""
        return {
            field.name
            for table in self._subject.docs
            if pictures.adds(table, self._subject.docs)
            for field in table.fields
        }

    def _base(self, picture: pictures.Picture) -> dict[str, Json]:
        """Fills only the fields that the class cannot live without.

        When the class refuses what Discord sends, something else goes
        in. Otherwise one wrong field would hide all the others.
        """
        base: dict[str, Json] = {}
        if self._tag is not None:
            base[self._tag] = self._subject.kind.__struct_config__.tag
        others = [f for p in self._pictures for f in p.fields]
        left = {
            name: self._candidates(name, [*picture.fields, *others])
            for name, ours in self._known.items()
            if ours.required
        }
        base.update({name: next(values) for name, values in left.items()})
        while isinstance(error := self._load(base), str):
            name = next(iter(_read_error(error)[0]), "")
            more = next(left.get(name, iter(())), msgspec.UNSET)
            if isinstance(more, msgspec.UnsetType):
                break
            base[name] = more
        return base

    def _candidates(
        self, name: str, fields: Sequence[shapes.Field]
    ) -> Iterator[Json]:
        """Returns values for a required field, the best ones first."""
        for field in fields:
            if field.name == name:
                if sample := self._maker.first(field.shape):
                    yield sample.value
        yield from _ANYTHING

    def _check_field(
        self, base: Mapping[str, Json], field: shapes.Field
    ) -> _Findings:
        ours = self._ours(field.name)
        if _VAGUE.search(ours) and self._owners.is_exact(field.shape):
            yield self._finding(
                field.name,
                report.Problem.PLAIN,
                f"Discord: {_describe(field)}. Phobos: {ours}",
                field.source,
            )
        for sample in self._maker.all(field.shape):
            yield from self._try(base, field, sample)
        if field.is_nullable:
            yield from self._try_null(base, field)
        if field.is_optional and field.name in base:
            rest = {k: v for k, v in base.items() if k != field.name}
            if isinstance(self._load(rest), str):
                yield self._finding(
                    field.name,
                    report.Problem.REQUIRED,
                    f"Discord: {_describe(field)}. "
                    f"Phobos: {self._ours(field.name)}, without a default",
                    field.source,
                )

    def _load(self, value: Json) -> msgspec.Struct | str:
        """Returns the object, or the error."""
        try:
            return models.decode(
                msgspec.json.encode(value), self._subject.kind
            )
        except errors.DecodeError as error:
            return str(error)

    def _try(
        self,
        base: Mapping[str, Json],
        field: shapes.Field,
        sample: samples.Sample,
    ) -> _Findings:
        """Loads one value of one field, and looks where it went."""
        value: dict[str, Json] = {**base, field.name: sample.value}
        result = self._load(value)
        if isinstance(result, str):
            yield self._explain(result, field, report.Problem.REFUSED)
            return
        ours = self._known.get(field.name)
        if ours is not None:
            attribute = getattr(result, ours.name)
            wrong = list(self._misfits(field, sample, attribute))
            yield from wrong
            if wrong:
                return
            if sample.value is None and attribute == ours.default:
                yield self._finding(
                    field.name,
                    report.Problem.LOST,
                    "Discord sends null to say yes, and the class cannot "
                    "tell it from nothing",
                    field.source,
                )
        for loss in arrival.losses({field.name: sample.value}, result):
            if not loss.is_unknown:  # The judge has reported the others.
                yield self._lost(loss, field.source)

    def _misfits(
        self, field: shapes.Field, sample: samples.Sample, attribute: object
    ) -> _Findings:
        if (
            sample.shape == _TEXT
            and self._is_secret(field)
            and not isinstance(attribute, models.Secret)
        ):
            yield self._finding(
                field.name,
                report.Problem.SECRET,
                f"Phobos: {self._ours(field.name)}",
                field.source,
            )
        for misfit in fitting.Judge(self._owners).misfits(
            sample, attribute, self._subject.kind, field.name
        ):
            yield report.Finding(
                self._name_of(misfit.kind),
                misfit.field,
                misfit.problem,
                misfit.words,
                misfit.source or field.source,
            )

    def _is_secret(self, field: shapes.Field) -> bool:
        """Checks for tokens, and for the address of a webhook."""
        place = field.source.partition(":")[2]
        heading = place.partition("#")[2] or place
        is_webhook = "Webhook" in self._subject.name + heading
        return bool(_SECRET.search(field.name)) or (
            field.name == "url" and is_webhook
        )

    def _try_null(
        self, base: Mapping[str, Json], field: shapes.Field
    ) -> _Findings:
        result = self._load({**base, field.name: None})
        if isinstance(result, str):
            yield self._explain(result, field, report.Problem.NULL)

    def _check_together(
        self,
        base: Mapping[str, Json],
        good: Sequence[shapes.Field],
        source: str,
    ) -> _Findings:
        """Loads all good fields at once, and one that is new."""
        value: dict[str, Json] = {}
        for field in good:
            if sample := self._maker.first(field.shape):
                value[field.name] = sample.value
        result = self._load({**base, **value})
        if isinstance(result, str):
            yield self._finding(
                "(all fields)", report.Problem.REFUSED, result, source
            )
            return
        for loss in arrival.losses(value, result):
            if not loss.is_unknown:
                yield self._lost(loss, source)
        result = self._load({**base, **value, **_FROM_TOMORROW})
        if isinstance(result, str):
            yield self._finding(
                "(a new field)",
                report.Problem.REFUSED,
                "the class refuses a field that it does not know",
                source,
            )

    def _load_example(self, example: shapes.Example) -> _Findings:
        """Loads JSON that Discord itself wrote."""
        result = self._load(example.value)
        if isinstance(result, str):
            names, words = _read_error(result)
            first = names[0] if names else "(example)"
            fields = [f for p in self._pictures for f in p.fields]
            yield report.Finding(
                name=self._subject.name,
                field=first,
                problem=report.Problem.REFUSED,
                words=words,
                source=example.address,
                echo_of=self._causes(
                    names, [f for f in fields if f.name == first]
                ),
            )
            return
        for loss in arrival.losses(example.value, result):
            yield self._lost(loss, example.address)

    def _lost(self, loss: arrival.Loss, source: str) -> report.Finding:
        problem, words = report.Problem.LOST, loss.words
        if loss.is_unknown:
            problem = report.Problem.MISSING
            words = f"Discord shows {shapes.show(loss.value)}"
        return report.Finding(
            name=self._name_of(loss.kind),
            field=loss.field,
            problem=problem,
            words=words,
            source=source,
            # The mistake may be a wrong class around this field.
            echo_of=frozenset(
                (self._name_of(kind), field) for kind, field in loss.way
            ),
        )

    def _name_of(self, kind: type) -> str:
        return self._names.get(kind, kind.__name__)

    def _explain(
        self, error: str, field: shapes.Field, problem: report.Problem
    ) -> report.Finding:
        """Says which field an error is really about."""
        names, words = _read_error(error)
        if len(names) > 1:
            words += f" at {'.'.join(names)}"
        first = names[0] if names else field.name
        if first != field.name:  # It is another field, tried on its own.
            return self._finding(
                first, report.Problem.REFUSED, words, field.source
            )
        return report.Finding(
            name=self._subject.name,
            field=first,
            problem=problem,
            words=f"Discord: {_describe(field)}. "
            f"Phobos: {self._ours(first)}. {words}",
            source=field.source,
            echo_of=self._causes(names, [field]),
        )

    def _causes(
        self, names: Sequence[str], fields: Sequence[shapes.Field]
    ) -> frozenset[tuple[str, str]]:
        """Finds the class and the field below that may be wrong.

        Args:
            names: The way to the mistake, such as `author` and `id`.
            fields: What Discord says about the first of them.
        """
        return frozenset(
            (self._name_of(kind), name)
            for name in names[1:2]
            for field in fields
            for kind in self._owners.below(field.shape)
        )


def _describe(field: shapes.Field) -> str:
    """Says what Discord calls the type of a field."""
    return f"{field.words}{', can be left out' if field.is_optional else ''}"


def _read_error(error: str) -> tuple[list[str], str]:
    """Returns the way to the field of an error, and what is wrong."""
    found = _ERROR.search(error)
    if found is None:
        return [], error
    names = re.findall(r"\.(\w+)", found["path"] or "")
    if absent := _ABSENT.search(found["words"]):
        names.append(absent[1])
    return names, found["words"]


def _unread_words(shape: shapes.Shape) -> str | None:
    """Returns the words that nobody understood, if there are any."""
    match shape:
        case shapes.Unread(words):
            return words
        case shapes.Many(item):
            return _unread_words(item)
        case shapes.Table(value):
            return _unread_words(value)
        case shapes.OneOf(options):
            return next(filter(None, map(_unread_words, options)), None)
        case _:
            return None
