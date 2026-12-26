"""Proves that every value of some JSON arrived in an object."""

from collections.abc import Iterator, Mapping, Sequence
import datetime
import enum
from typing import cast

import msgspec

from compare_models import library
from compare_models import shapes
from phobos import models

type Json = shapes.Json


class Loss(msgspec.Struct, frozen=True):
    """A value that did not arrive."""

    kind: type
    """The class that lost it. This can be a class deep inside."""

    field: str
    value: Json
    words: str
    is_unknown: bool = False
    """Whether the class has no such field."""

    way: tuple[tuple[type, str], ...] = ()
    """The classes and the fields around it, from the outermost one."""


def losses(value: Json, result: msgspec.Struct) -> Iterator[Loss]:
    """Compares JSON with the object that it became.

    It reads every attribute, writes the object again, and allows for
    IDs, dates, bits, and numbers as text.
    """
    if isinstance(value, dict):
        written = cast("Json", msgspec.json.decode(models.encode(result)))
        yield from _compare_object(value, result, written)


def _compare_object(
    value: dict[str, Json],
    result: msgspec.Struct,
    written: Json,
    way: tuple[tuple[type, str], ...] = (),
) -> Iterator[Loss]:
    kind = type(result)
    known = library.fields(kind)
    again = written if isinstance(written, dict) else {}
    for name, inner in value.items():
        place = Loss(kind, name, inner, "no such field", way=way)
        if name == library.tag(kind):
            if again.get(name) != inner:
                words = f"it became {again.get(name)}"
                yield msgspec.structs.replace(place, words=words)
            continue
        field = known.get(name)
        if field is None:
            yield msgspec.structs.replace(place, is_unknown=True)
            continue
        attribute = getattr(result, field.name)
        # Some classes leave out a default when they write JSON.
        back = again.get(name, inner)
        yield from _compare(inner, attribute, back, place)


def _compare(
    value: Json, attribute: object, written: Json, place: Loss
) -> Iterator[Loss]:
    """Compares one value, and what is inside it."""
    if isinstance(value, dict) and isinstance(attribute, msgspec.Struct):
        way = (*place.way, (place.kind, place.field))
        yield from _compare_object(value, attribute, written, way)
    elif isinstance(value, dict) and library.is_table(attribute):
        yield from _compare_table(value, attribute, written, place)
    elif isinstance(value, list) and library.is_sequence(attribute):
        yield from _compare_list(value, attribute, written, place)
    elif not _is_same(value, attribute) or not _is_same_json(value, written):
        words = f"{shapes.show(value)} became {attribute!r}"
        yield msgspec.structs.replace(place, words=words)


def _compare_table(
    value: dict[str, Json],
    attribute: Mapping[object, object],
    written: Json,
    place: Loss,
) -> Iterator[Loss]:
    items = {key(name): one for name, one in attribute.items()}
    again = written if isinstance(written, dict) else {}
    for name, inner in value.items():
        if name in items and name in again:
            yield from _compare(inner, items[name], again[name], place)
        else:
            words = f"the key {name!r} is gone"
            yield msgspec.structs.replace(place, words=words)


def _compare_list(
    value: list[Json],
    attribute: Sequence[object],
    written: Json,
    place: Loss,
) -> Iterator[Loss]:
    again = written if isinstance(written, list) else []
    if not len(value) == len(attribute) == len(again):
        words = f"{len(value)} items became {len(attribute)}"
        yield msgspec.structs.replace(place, words=words)
        return
    for inner, one, back in zip(value, attribute, again, strict=True):
        yield from _compare(inner, one, back, place)


def key(name: object) -> str:
    """Writes the key of a `dict` the way JSON has it."""
    if isinstance(name, enum.Enum):
        name = name.value
    return str(int(name)) if isinstance(name, int) else str(name)


def _is_same(value: Json, attribute: object) -> bool:
    """Compares a simple value with the attribute."""
    plain: object = attribute
    if isinstance(attribute, datetime.datetime):
        return _moment(value) == attribute
    if isinstance(attribute, enum.Enum):
        plain = attribute.value
    elif isinstance(attribute, int) and not isinstance(attribute, bool):
        plain = int(attribute)  # It may be an ID.
    elif isinstance(attribute, models.Custom):
        plain = attribute.to_json()
    elif isinstance(attribute, msgspec.Raw):
        plain = msgspec.json.decode(attribute)
    if isinstance(value, bool) or isinstance(plain, bool):
        return value is plain
    return value == plain or (isinstance(plain, int) and value == str(plain))


def _is_same_json(value: Json, written: Json) -> bool:
    """Compares what went in with what comes out."""
    if value == written or str(value) == str(written):
        return True
    moment = _moment(value)
    return moment is not None and moment == _moment(written)


def _moment(value: Json) -> datetime.datetime | None:
    """Reads a date, which can also be the seconds since 1970."""
    if isinstance(value, str):
        try:
            return datetime.datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, int | float):
        return datetime.datetime.fromtimestamp(value, datetime.UTC)
    return None
