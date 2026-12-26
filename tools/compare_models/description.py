"""Turns Discord's API description into objects and lists."""

from collections.abc import Iterator, Mapping
import pathlib
from typing import cast

import msgspec

from compare_models import shapes
from compare_models import wording

type Schema = dict[str, shapes.Json]

_START = "#/components/schemas/"
_SHORT = {"int32": "integer", "int64": "integer"}
_REMARKS = {
    "description",
    "title",
    "format",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "uniqueItems",
    "minItems",
    "maxItems",
}
"""What says nothing about the type."""

_SIMPLE = {
    "string": shapes.Kind.TEXT,
    "integer": shapes.Kind.INTEGER,
    "number": shapes.Kind.NUMBER,
    "boolean": shapes.Kind.BOOLEAN,
    "null": shapes.Kind.NULL,
}
_FORMATS = {"snowflake": shapes.Kind.ID, "date-time": shapes.Kind.TIME}


def read(folder: pathlib.Path) -> shapes.Discord:
    """Reads the API description.

    Args:
        folder: A clone of `discord-api-spec`.

    Raises:
        FileNotFoundError: This is another folder.
    """
    file = folder / "specs" / "openapi.json"
    if not file.exists():
        raise FileNotFoundError(
            f"{file} is missing. Clone discord-api-spec and pass the clone."
        )
    whole = cast("Schema", msgspec.json.decode(file.read_bytes()))
    return _Description(whole).discord()


class _Description:
    """All schemas together, because they refer to each other."""

    def __init__(self, whole: Schema) -> None:
        self._whole = whole
        components = _object(whole.get("components"))
        self._schemas = {
            name: _object(schema)
            for name, schema in _object(components.get("schemas")).items()
        }
        self._values = {
            name: values
            for name, schema in self._schemas.items()
            if (values := _read_values(f"api:{name}", schema))
        }

    def discord(self) -> shapes.Discord:
        """Reads everything."""
        things: dict[str, shapes.Thing] = {
            values.address: values for values in self._values.values()
        }
        for name, schema in self._schemas.items():
            if self._has_fields(schema):
                address = f"api:{name}"
                fields = tuple(self._fields(address, schema))
                things[address] = shapes.Structure(address, fields)
        answers = {f"api:{name}" for name in self._names_in_answers()}
        return shapes.Discord(
            things=things,
            names={address: (address,) for address in things},
            optional=frozenset(things.keys() - answers),
        )

    def _names_in_answers(self) -> set[str]:
        """Returns the schemas that a call can bring back."""
        waiting: list[str] = []
        for path in _object(self._whole.get("paths")).values():
            for call in _object(path).values():
                if isinstance(call, dict):
                    waiting += _references(call.get("responses"))
        seen: set[str] = set()
        while waiting:
            reference = waiting.pop()
            if reference not in seen:
                seen.add(reference)
                waiting += _references(self._find(reference))
        return {
            reference.removeprefix(_START)
            for reference in seen
            if reference.startswith(_START)
        }

    def _find(self, reference: str) -> shapes.Json:
        found: shapes.Json = self._whole
        for part in reference.removeprefix("#/").split("/"):
            found = _object(found)[part]
        return found

    def _has_fields(self, schema: Schema) -> bool:
        return "properties" in schema or any(
            self._has_fields(self._resolve(base))
            for base in _schemas_in(schema, "allOf")
        )

    def _fields(self, address: str, schema: Schema) -> Iterator[shapes.Field]:
        """Reads the fields of an object, and those of its bases."""
        for base in _schemas_in(schema, "allOf"):
            yield from self._fields(address, self._resolve(base))
        required = schema.get("required") or []
        assert isinstance(required, list)
        for name, value in _object(schema.get("properties")).items():
            shape, is_nullable = self._read_nullable(_object(value))
            yield shapes.Field(
                name=name,
                shape=wording.permissions_if_named(name, shape),
                source=address,
                words=_words(_object(value)),
                is_optional=name not in required,
                is_nullable=is_nullable,
            )

    def _resolve(self, schema: Schema) -> Schema:
        reference = schema.get("$ref")
        return (
            _object(self._find(reference))
            if isinstance(reference, str)
            else schema
        )

    def _read_nullable(self, schema: Schema) -> tuple[shapes.Shape, bool]:
        """Reads a type, and whether it may be null."""
        shape = self._read_shape(schema)
        if not isinstance(shape, shapes.OneOf):
            return shape, False
        nothing = shapes.Plain(shapes.Kind.NULL)
        rest = tuple(o for o in shape.options if o != nothing)
        if len(rest) == len(shape.options):
            return shape, False
        return (rest[0] if len(rest) == 1 else shapes.OneOf(rest)), True

    def _read_shape(self, schema: Schema) -> shapes.Shape:
        """Reads everything that can stand where a type stands."""
        reference = schema.get("$ref")
        if isinstance(reference, str):
            return self._read_reference(reference)
        if options := [
            *_schemas_in(schema, "oneOf"),
            *_schemas_in(schema, "anyOf"),
        ]:
            return _one_of([self._read_shape(option) for option in options])
        only = schema.get("enum")
        if isinstance(only, list):
            return self._read_enum(schema, only)
        if schema.keys() <= _REMARKS:
            return shapes.Plain(shapes.Kind.ANYTHING)
        return self._read_type(schema)

    def _read_type(self, schema: Schema) -> shapes.Shape:
        """Reads a schema that says its `type`."""
        match schema.get("type"):
            case list(kinds):
                return _one_of(
                    [self._read_type(schema | {"type": k}) for k in kinds]
                )
            case "array":
                items = _object(schema.get("items"))
                return shapes.Many(self._read_shape(items))
            case "object":
                return self._read_table(schema)
            case str(kind):
                form = str(schema.get("format"))
                return shapes.Plain(_FORMATS.get(form, _SIMPLE[kind]))
            case _:
                return shapes.Unread(_words(schema))

    def _read_reference(self, reference: str) -> shapes.Shape:
        name = reference.removeprefix(_START)
        schema = self._schemas[name]
        if name in self._values:
            return shapes.Choice(f"api:{name}")
        if self._has_fields(schema):
            return shapes.Reference(f"api:{name}")
        if "oneOf" in schema:
            return shapes.Unread(name)  # It can hold itself.
        return self._read_shape(schema)

    def _read_enum(
        self, schema: Schema, only: list[shapes.Json]
    ) -> shapes.Shape:
        """Reads some values of a list, such as the type of a button."""
        values = tuple(v for v in only if isinstance(v, int | str))
        for base in _schemas_in(schema, "allOf"):
            shape = self._read_shape(base)
            if isinstance(shape, shapes.Choice):
                return shapes.Choice(shape.address, only=values)
        return shapes.Unread(_words(schema))

    def _read_table(self, schema: Schema) -> shapes.Shape:
        """Reads an object whose keys are data."""
        if "properties" in schema:
            return shapes.Unread("an object without a name")
        value = schema.get("additionalProperties")
        if isinstance(value, dict):
            return shapes.Table(self._read_shape(value))
        return shapes.Table(shapes.Plain(shapes.Kind.ANYTHING))


def _object(value: shapes.Json) -> Schema:
    """Returns an object, or an empty one when there is none."""
    return value if isinstance(value, dict) else {}


def _schemas_in(schema: Mapping[str, shapes.Json], key: str) -> list[Schema]:
    found = schema.get(key)
    return [_object(v) for v in found] if isinstance(found, list) else []


def _one_of(options: list[shapes.Shape]) -> shapes.Shape:
    unique = tuple(dict.fromkeys(options))
    return unique[0] if len(unique) == 1 else shapes.OneOf(unique)


def _references(value: shapes.Json) -> Iterator[str]:
    """Finds every `$ref` below a value."""
    if isinstance(value, dict):
        reference = value.get("$ref")
        if isinstance(reference, str):
            yield reference
        for inner in value.values():
            yield from _references(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _references(inner)


def _read_values(address: str, schema: Schema) -> shapes.Values | None:
    """Reads a schema that only lists constants."""
    options = _schemas_in(schema, "oneOf")
    rows: list[shapes.Value] = []
    for option in options:
        value = option.get("const")
        if not isinstance(value, int | str):
            return None
        title = option.get("title")
        name = shapes.constant(title) if isinstance(title, str) else None
        rows.append(shapes.Value(value=value, name=name))
    return shapes.Values(address, tuple(rows)) if rows else None


def _words(schema: Schema) -> str:
    """Says in a few words what a schema is."""
    reference = schema.get("$ref")
    if isinstance(reference, str):
        return reference.removeprefix(_START)
    options = [
        option
        for key in ("oneOf", "anyOf", "allOf")
        for option in _schemas_in(schema, key)
    ]
    kind = schema.get("type")
    if isinstance(kind, list):
        options = [schema | {"type": one} for one in kind]
    if options:
        words = dict.fromkeys(map(_words, options))
        return " or ".join(sorted(words, key="null".__eq__))
    if kind == "array":
        item = _words(_object(schema.get("items")))
        return f"array of ({item})" if " or " in item else f"array of {item}"
    if kind == "object" and isinstance(
        value := schema.get("additionalProperties"), dict
    ):
        return f"object of {_words(value)}"
    form = schema.get("format") if kind != "null" else None
    return _SHORT.get(str(form), str(form or kind or "any JSON"))
