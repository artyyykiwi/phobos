"""Makes JSON that Discord could send."""

from collections.abc import Container, Iterator

import msgspec

from compare_models import shapes

type Json = shapes.Json

NUMBER_FROM_TOMORROW = 987_654
TEXT_FROM_TOMORROW = "from_tomorrow"
BIT_FROM_TOMORROW = 1 << 45

_SIMPLE: dict[shapes.Kind, tuple[Json, ...]] = {
    shapes.Kind.TEXT: ("some text",),
    shapes.Kind.INTEGER: (4321,),
    shapes.Kind.NUMBER: (43.25,),
    shapes.Kind.BOOLEAN: (True, False),
    shapes.Kind.ID: ("175928847299117063",),
    shapes.Kind.TIME: ("2026-12-26T10:20:30.125000+00:00",),
    shapes.Kind.SECONDS: (1_798_280_430,),
    shapes.Kind.PERMISSIONS: (str(1 << 3 | BIT_FROM_TOMORROW),),
    shapes.Kind.NULL: (None,),
    shapes.Kind.ANYTHING: ("some text", 4321, {"some": ["data"]}),
}
_INTEGER = shapes.Plain(shapes.Kind.INTEGER)
_NUMBER = shapes.Plain(shapes.Kind.NUMBER)
_TEXT = shapes.Plain(shapes.Kind.TEXT)
_ID = shapes.Plain(shapes.Kind.ID)
_DEEP = 5
"""From here on, lists are empty. Some objects contain themselves."""


class Sample(msgspec.Struct, frozen=True):
    """JSON, and what each part of it is."""

    shape: shapes.Shape
    """Never `OneOf`, because one of the options was chosen."""

    value: Json
    parts: tuple[tuple[str | int, "Sample"], ...] = ()
    """The samples inside, by their key or their position."""


class Maker:
    """Makes samples for everything that Discord describes."""

    def __init__(
        self, discord: shapes.Discord, checked: Container[str]
    ) -> None:
        """Remembers what to make samples of.

        Args:
            discord: The documentation and the API description.
            checked: The addresses that a class stands for. Another
                check looks at all fields of these.
        """
        self._discord = discord
        self._checked = checked

    def all(self, shape: shapes.Shape, depth: int = 0) -> Iterator[Sample]:
        """Makes one sample for each way to fill this shape.

        `Unread` has none. A list of it is empty, which is always right.
        """
        if isinstance(shape, shapes.Plain):
            for value in _SIMPLE[shape.kind]:
                yield Sample(shape, value)
        elif isinstance(shape, shapes.Fixed):
            yield Sample(shape, shape.value)
        elif isinstance(shape, shapes.Choice):
            for value in self._choices(shape):
                yield Sample(shape, value)
        elif isinstance(shape, shapes.OneOf):
            yield from self._options(shape.options, depth)
        elif isinstance(shape, shapes.Many):
            yield from self._lists(shape, depth)
        elif isinstance(shape, shapes.Table):
            yield from self._tables(shape, depth)
        elif isinstance(shape, shapes.Reference):
            structure = self._discord.structure(shape.address)
            if structure is not None:
                yield self._object(shape, structure, depth)

    def first(self, shape: shapes.Shape, depth: int = 0) -> Sample | None:
        """Makes one sample, if that is possible."""
        return next(self.all(shape, depth), None)

    def _options(
        self, options: tuple[shapes.Shape, ...], depth: int
    ) -> Iterator[Sample]:
        for option in options:
            if option == _INTEGER and _NUMBER in options:
                continue  # A `float` may hold an integer too.
            for sample in self.all(option, depth):
                if option in {_INTEGER, _NUMBER} and _ID in options:
                    yield Sample(_ID, 4321)  # It is an ID all the same.
                else:
                    yield sample

    def _choices(self, shape: shapes.Choice) -> Iterator[Json]:
        values = self._discord.values(shape.address)
        if shape.only or values is None:
            yield from shape.only
            return
        found = [row.value for row in values.rows if row.value != ""]
        if values.are_bits:
            bits = int(found[0]) | BIT_FROM_TOMORROW
            yield str(bits) if shape.as_text else bits
            return
        for value in dict.fromkeys((found[0], found[-1])):
            yield str(value) if shape.as_text else value
        if isinstance(found[0], str):
            yield TEXT_FROM_TOMORROW
        else:
            new = NUMBER_FROM_TOMORROW
            yield str(new) if shape.as_text else new

    def _lists(self, shape: shapes.Many, depth: int) -> Iterator[Sample]:
        nothing = Sample(shape, [])
        if depth >= _DEEP:
            yield nothing
            return
        items = self._inside(shape.item, depth)
        if shape.count is not None:
            items = (items * shape.count)[: shape.count]
        elif len(items) == 1:
            items *= 2  # `tuple[X]` would take one, and only one.
        yield Sample(
            shape, [item.value for item in items], tuple(enumerate(items))
        )
        if depth == 0 and shape.count is None:
            yield nothing

    def _inside(self, shape: shapes.Shape, depth: int) -> list[Sample]:
        """Makes what goes into a list: every option, or only one.

        Deeper lists get one, because all of them would be millions.
        """
        if depth:
            return [one] if (one := self.first(shape, depth + 1)) else []
        return list(self.all(shape, depth + 1))

    def _tables(self, shape: shapes.Table, depth: int) -> Iterator[Sample]:
        items = self._inside(shape.value, depth)
        # Digits fit IDs, numbers and text, whatever the class expects.
        start = "de-" if shape.key == _TEXT else ""
        parts = {
            f"{start}{key}": item for key, item in enumerate(items, start=1)
        }
        yield Sample(
            shape,
            {key: item.value for key, item in parts.items()},
            tuple(parts.items()),
        )

    def _object(
        self,
        shape: shapes.Reference,
        structure: shapes.Structure,
        depth: int,
    ) -> Sample:
        """Fills an object.

        Everything goes in when no other check looks at this object.
        """
        is_checked = shape.address in self._checked or depth > 1
        parts: dict[str | int, Sample] = {}
        for field in structure.fields:
            if (is_checked and field.is_optional) or depth > 2 * _DEEP:
                continue
            if sample := self.first(field.shape, depth + 1):
                parts[field.name] = sample
        return Sample(
            shape,
            {str(name): part.value for name, part in parts.items()},
            tuple(parts.items()),
        )
