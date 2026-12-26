"""What Discord says about its objects, whoever said it.

The documentation and the API description both become these. So a check
never has to know where a field came from.
"""

from collections.abc import Mapping
import enum
import re

import msgspec

_SHOWN = 60
"""So many letters of a value fit into a report."""

type Json = dict[str, "Json"] | list["Json"] | str | int | float | bool | None


class Kind(enum.Enum):
    """The simple things that a field can hold."""

    TEXT = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ID = "snowflake"
    TIME = "ISO8601 timestamp"
    SECONDS = "Unix time in seconds"
    PERMISSIONS = "permissions, as text"
    NULL = "null"
    ANYTHING = "any JSON"


class Shape(msgspec.Struct, frozen=True):
    """What a field can hold."""


class Plain(Shape, frozen=True):
    """One simple value."""

    kind: Kind


class Fixed(Shape, frozen=True):
    """Always the same number, such as the type of a button."""

    value: int


class Choice(Shape, frozen=True):
    """One of the values in a list, or bits from a list of flags."""

    address: str
    only: tuple[int | str, ...] = ()
    """The values that are possible here. Empty means all of them."""

    as_text: bool = False
    """Whether a number is written as text."""


class Reference(Shape, frozen=True):
    """Another object."""

    address: str
    is_partial: bool = False


class Many(Shape, frozen=True):
    """A list."""

    item: Shape
    count: int | None = None


class Table(Shape, frozen=True):
    """An object whose keys are data, such as IDs."""

    value: Shape
    key: Shape | None = None
    """What the keys are, when Discord says it."""


class OneOf(Shape, frozen=True):
    """Any of several shapes."""

    options: tuple[Shape, ...]


class Unread(Shape, frozen=True):
    """Words that only a person can understand."""

    words: str


class Field(msgspec.Struct, frozen=True):
    """One field of an object."""

    name: str
    shape: Shape
    source: str
    """The address of the object that has it."""

    words: str
    """What Discord calls the type."""

    is_optional: bool = False
    is_nullable: bool = False


class Structure(msgspec.Struct, frozen=True):
    """An object with fields."""

    address: str
    fields: tuple[Field, ...]


class Value(msgspec.Struct, frozen=True):
    """One row of a list of values."""

    value: int | str
    name: str | None = None


class Values(msgspec.Struct, frozen=True):
    """A list of numbers or texts that mean something."""

    address: str
    rows: tuple[Value, ...]
    are_bits: bool = False


class Example(msgspec.Struct, frozen=True):
    """A block of JSON."""

    address: str
    value: Json
    is_broken: bool = False


class Unknown(msgspec.Struct, frozen=True):
    """A table that has no form that the script knows."""

    address: str
    columns: str


type Thing = Structure | Values | Example | Unknown


class Discord(msgspec.Struct, frozen=True):
    """Everything that one source says. Two of them can be joined."""

    things: Mapping[str, Thing]
    """By address, such as `docs:resources/user.mdx#User Structure`."""

    names: Mapping[str, tuple[str, ...]]
    """The addresses that a longer or shorter spelling can mean."""

    optional: frozenset[str]
    """What nobody has to map: it only travels to Discord, or it only
    leads to other objects."""

    complaints: tuple[str, ...] = ()
    """What could not be read at all."""

    def join(self, other: "Discord") -> "Discord":
        """Returns both together."""
        return Discord(
            things={**self.things, **other.things},
            names={**self.names, **other.names},
            optional=self.optional | other.optional,
            complaints=self.complaints + other.complaints,
        )

    def structure(self, address: str) -> Structure | None:
        """Finds an object with fields."""
        thing = self.things.get(address)
        return thing if isinstance(thing, Structure) else None

    def values(self, address: str) -> Values | None:
        """Finds a list of values."""
        thing = self.things.get(address)
        return thing if isinstance(thing, Values) else None


def show(value: Json) -> str:
    """Writes the start of a value, because some are very long."""
    text = msgspec.json.encode(value).decode()
    return text if len(text) <= _SHOWN else f"{text[:_SHOWN]}..."


def constant(text: str) -> str:
    """Writes a name like a constant: `Action Row` is `ACTION_ROW`."""
    return re.sub(r"[^0-9A-Za-z]+", "_", text).strip("_").upper()
