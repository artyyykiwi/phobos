"""Packs the data of a button into the text that a click brings back.

The text is `name~data`. The data is four bytes that stand for the names
of the fields, and then the values as MessagePack. All of it is written
in base64, as in URLs. A state without fields has no data.

If only one person may use it, the text is `name@` and their ID in 11
characters, and then the same data. Phobos 0.0.3 and older do not know
the `@`. So they call such a button unknown, and never run it for
everybody.

Both forms are a promise. Messages stay for years, and their buttons
must still work after an update of Phobos. So do not change them. A
better form needs another character in the place of `~` and `@`.
"""

import base64
from collections.abc import Iterator, Sequence
import itertools
import re
from typing import Any, Final, TypeGuard
import zlib

import msgspec
import msgspec.inspect

from phobos import models

_FOR_ALL: Final = "~"
_FOR_ONE: Final = "@"
"""One of the two stands after the name. No name has them."""

_WHOLE: Final = re.compile(r"([-\w]{1,32})([~@])(.*)", re.ASCII | re.DOTALL)
_OWNER_SIZE: Final = 11
"""How long an ID is in base64. It has 8 bytes."""

_NAME: Final = re.compile(r"[-\w]{1,32}", re.ASCII)
_MARK_SIZE: Final = 4
_MOST_TRIES: Final = 10_000
"""How many older forms of a state to try. Nobody has so many."""

_REFUSED: Final = (
    msgspec.inspect.StructType,
    msgspec.inspect.TypedDictType,
    msgspec.inspect.DataclassType,
    msgspec.inspect.NamedTupleType,
    msgspec.inspect.AnyType,
)
"""Types that could come back with a wrong value.

The mark in the data stands for the fields of the state, but not for
those of a class inside it. So a value would get lost after one of them
has a new name, and nobody would notice. `Any` can hide such a class.
"""


class Empty(models.Model, frozen=True, kw_only=True):
    """The state of a button that needs no data."""


def is_name(value: object) -> bool:
    """Whether a button, a menu or a form can have this name."""
    return isinstance(value, str) and _NAME.fullmatch(value) is not None


class Whole(msgspec.Struct, frozen=True, kw_only=True):
    """What stands in a `custom_id`."""

    name: str
    owner: str | None = None
    """The only person who may use it, as `read_owner` wants it."""

    data: str


def split(custom_id: str) -> Whole | None:
    """Takes a `custom_id` apart.

    Returns:
        The parts, or `None` if Phobos did not make this text. The owner
        and the data can still be wrong.
    """
    found = _WHOLE.fullmatch(custom_id)
    if found is None:
        return None
    name, separator, data = found.groups()
    if separator == _FOR_ALL:
        return Whole(name=name, data=data)
    return Whole(name=name, owner=data[:_OWNER_SIZE], data=data[_OWNER_SIZE:])


def join(name: str, data: bytes, owner_id: int | None = None) -> str:
    """Puts a `custom_id` together.

    Args:
        name: The name of the button.
        data: What `write` made of its state.
        owner_id: The only person who may use it, if there is one.
    """
    if owner_id is None:
        return f"{name}{_FOR_ALL}{_encode(data)}"
    return f"{name}{_FOR_ONE}{_encode(owner_id.to_bytes(8))}{_encode(data)}"


def read_owner(owner: str) -> int:
    """Reads the ID of the only person who may use it.

    Raises:
        ValueError: Something is missing or changed.
    """
    raw = base64.b64decode(f"{owner}=", altchars=b"-_", validate=True)
    owner_id = int.from_bytes(raw)
    # Several texts mean the same bytes, but Phobos writes only one.
    if len(owner) != _OWNER_SIZE or _encode(raw) != owner:
        raise ValueError("This is no ID as Phobos writes it.")
    return owner_id


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def check_kind(kind: type[models.Model]) -> None:
    """Refuses a class of states that could not come back as they were.

    Raises:
        ValueError: The type of a field cannot travel in a button.
    """
    try:
        for field in msgspec.structs.fields(kind):
            info = msgspec.inspect.type_info(field.type)
            if name := next(_find_strangers(info), ""):
                raise ValueError(
                    f"{field.name!r} holds {name}, which cannot travel. Use "
                    "IDs, numbers, text, enums and tuples of them, but no "
                    "secrets and no other classes."
                )
    except (TypeError, NameError) as error:  # msgspec does not know it.
        raise ValueError(str(error)) from None


def write(state: models.Model, kind: type[models.Model]) -> bytes:
    """Writes the data of a state.

    Args:
        state: The values.
        kind: The class that will read them again.

    Raises:
        ValueError: A value or its type cannot travel in a button.
    """
    check_kind(kind)
    fields = _list_fields(kind)
    if not fields:
        return b""
    try:
        values = msgspec.msgpack.encode(
            [getattr(state, field.name) for field in fields], enc_hook=_write
        )
    except (TypeError, OverflowError) as error:
        raise ValueError(str(error)) from None
    _check_types(values, fields)
    return _mark(fields) + values


def read[S: models.Model](data: str | bytes, kind: type[S]) -> S:
    """Reads the data of a state, also after some changes of its class.

    The class may have new fields with a default, and another order.

    Args:
        data: What stands in the `custom_id`, or what `write` returned.
        kind: What to make of it.

    Raises:
        ValueError: The data does not fit. The text may show a value, so
            keep it out of the log.
    """
    if isinstance(data, str):
        padding = "=" * (-len(data) % 4)
        data = base64.b64decode(data + padding, altchars=b"-_", validate=True)
    try:
        return kind(**_read_values(data, _list_fields(kind)))
    except TypeError as error:  # A required field is missing.
        raise ValueError(str(error)) from None


def _read_values(
    raw: bytes, fields: Sequence[msgspec.structs.FieldInfo]
) -> dict[str, Any]:
    """Returns the values by the names of their fields."""
    if not raw:
        return {}
    mark, values = raw[:_MARK_SIZE], raw[_MARK_SIZE:]
    written = msgspec.msgpack.decode(values, type=list[msgspec.Raw])
    # Some fields may be new. So look for those that it had back then.
    # Without new ones, the first try is right.
    known = itertools.combinations(fields, len(written))
    for before in itertools.islice(known, _MOST_TRIES):
        if _mark(before) == mark:
            return {
                field.name: _read_value(field, value)
                for field, value in zip(before, written, strict=True)
            }
    raise ValueError("A field has another name now, or it is gone.")


def _check_types(
    values: bytes, fields: Sequence[msgspec.structs.FieldInfo]
) -> None:
    """Refuses values that nobody could read again.

    msgspec does not look at the types when somebody makes a struct. So
    without this, a wrong value would show up only after a click.
    """
    written = msgspec.msgpack.decode(values, type=list[msgspec.Raw])
    for field, value in zip(fields, written, strict=True):
        try:
            _read_value(field, value)
        except ValueError:  # Its text can show the value.
            raise ValueError(
                f"The value of {field.name!r} does not fit its type."
            ) from None


def _read_value(field: msgspec.structs.FieldInfo, value: msgspec.Raw) -> Any:  # noqa: ANN401
    return msgspec.msgpack.decode(value, type=field.type, dec_hook=_read)


def _find_strangers(kind: object) -> Iterator[str]:
    """Returns the names of all classes in a type that cannot travel.

    Args:
        kind: What msgspec knows about the type, or a part of that.
    """
    if _is_tuple(kind):
        for part in kind:
            yield from _find_strangers(part)
    elif isinstance(kind, _REFUSED) or (
        isinstance(kind, msgspec.inspect.CustomType)
        and not _has_plain_form(kind.cls)
    ):
        yield getattr(kind, "cls", Any).__name__
    elif isinstance(kind, msgspec.inspect.Type):
        for name in kind.__struct_fields__:  # Like `item_type`.
            yield from _find_strangers(getattr(kind, name))


def _is_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    return isinstance(value, tuple)


def _has_plain_form(kind: type) -> bool:
    """Whether it can become plain data that everybody may read."""
    return issubclass(kind, models.Custom) and not issubclass(
        kind, models.Secret
    )


def _list_fields(
    kind: type[models.Model],
) -> list[msgspec.structs.FieldInfo]:
    """Returns the fields in an order that their class cannot change."""
    return sorted(
        msgspec.structs.fields(kind), key=lambda field: field.encode_name
    )


def _mark(fields: Sequence[msgspec.structs.FieldInfo]) -> bytes:
    """Returns the bytes that stand for the names of some fields.

    Without them, a value could end up in another field after somebody
    removed one.
    """
    names = " ".join(field.encode_name for field in fields)
    return zlib.crc32(names.encode()).to_bytes(_MARK_SIZE)


def _write(value: object) -> object:
    """Writes a type that msgspec does not know."""
    if isinstance(value, models.Snowflake):
        return int(value)  # Half as long as its digits.
    if isinstance(value, models.Custom) and _has_plain_form(type(value)):
        return value.to_json()
    raise TypeError(f"{type(value).__name__} cannot be in it.")


def _read(kind: type, value: Any) -> Any:  # noqa: ANN401
    """Reads a type that msgspec does not know."""
    if issubclass(kind, models.Custom):
        return kind.from_json(value)
    raise TypeError(f"{kind.__name__} cannot be in it.")
