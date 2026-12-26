"""Decides what a complete object looks like."""

from collections.abc import Sequence
import re

import msgspec

from compare_models import library
from compare_models import shapes

_VAGUE = (shapes.Kind.TEXT, shapes.Kind.INTEGER)
"""The API description often says only this much."""

_ADDS = re.compile(r"\b(Extra|Additional)\b")


class Picture(msgspec.Struct, frozen=True):
    """One complete view of an object: a schema, or tables together."""

    source: str
    fields: tuple[shapes.Field, ...]
    is_partial: bool = False
    """Whether the class leaves out fields on purpose."""


class Subject(msgspec.Struct, frozen=True):
    """One class, and what it stands for."""

    name: str
    kind: library.Fields
    docs: tuple[shapes.Structure, ...]
    api: tuple[shapes.Structure, ...]
    partial_of: tuple[shapes.Structure, ...]
    examples: tuple[shapes.Example, ...]


def draw(subject: Subject) -> list[Picture]:
    """Decides which tables belong together.

    Tables add to each other when they say so, or have no field in
    common. Otherwise each is a different form of the object, and then
    a field that one of them does not have can be missing.
    """
    adding = [t for t in subject.docs if adds(t, subject.docs)]
    forms = [t for t in subject.docs if t not in adding]
    if adding and not forms:
        forms, adding = adding[:1], adding[1:]
    pictures = [
        Picture(
            source=form.address,
            fields=(*form.fields, *(f for t in adding for f in t.fields)),
        )
        for form in forms
    ]
    for schema in subject.api:
        pictures.append(Picture(schema.address, schema.fields))
    for whole in subject.partial_of:
        pictures.append(Picture(whole.address, whole.fields, is_partial=True))
    return pictures


def adds(table: shapes.Structure, tables: Sequence[shapes.Structure]) -> bool:
    """Checks whether a table only adds fields to the others."""
    if _ADDS.search(table.address):
        return True
    names = {field.name for field in table.fields}
    return not any(
        names & {field.name for field in other.fields}
        for other in tables
        if other is not table and not _ADDS.search(other.address)
    )


def sharpen(
    schema: shapes.Structure, docs: Sequence[shapes.Structure]
) -> shapes.Structure:
    """Lets the documentation explain what a schema leaves open.

    The API description calls `flags_new` a string. Only the
    documentation says that it is a number, and which bits it has.

    Args:
        schema: An object in the API description.
        docs: The tables about the same object.
    """
    known = [field for table in docs for field in table.fields]
    fields: list[shapes.Field] = []
    for field in schema.fields:
        better = (
            _sharpen(field.shape, other.shape)
            for other in known
            if other.name == field.name
        )
        shape = next(filter(None, better), field.shape)
        fields.append(msgspec.structs.replace(field, shape=shape))
    return msgspec.structs.replace(schema, fields=tuple(fields))


def _sharpen(shape: shapes.Shape, better: shapes.Shape) -> shapes.Shape | None:
    """Returns the better shape, if it says more about the same."""
    if isinstance(shape, shapes.Plain) and shape.kind in _VAGUE:
        if isinstance(better, shapes.Plain | shapes.Choice | shapes.Fixed):
            return better
        if isinstance(better, shapes.OneOf) and shape in better.options:
            return better
    if isinstance(shape, shapes.Table) and shape.key is None:
        if isinstance(better, shapes.Table):
            return shapes.Table(shape.value, better.key)
    return None
