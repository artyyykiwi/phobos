"""Reads Discord's description of the data in its calls.

`discord_calls.json` is a part of Discord's API description, as it was on
26 December 2026. The code here makes values that such a description
allows, and checks what a client really sent.
"""

from collections.abc import Iterator
import datetime
import itertools
import json
import pathlib
import re
from typing import Any

type Schema = dict[str, Any]

_FILE = json.loads(
    pathlib.Path(__file__).with_name("discord_calls.json").read_bytes()
)
CALLS: dict[str, Schema] = _FILE["calls"]
"""What each method must send, by the name of the method."""

PICTURE = b"\x89PNG\r\n\x1a\n and more"
MOMENT = "2030-01-02T03:04:05+00:00"
KINDS = {
    "string": str,
    "integer": int,
    "number": int | float,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}
PERMISSIONS = {"allow", "deny", "permissions", "default_member_permissions"}
"""Fields with a number that Discord wants as text.

This is the one place where the description of 26 December 2026 says
something else than the pages: "All permissions are serialized as
strings, including the `allow` and `deny` fields in overwrites."
"""


def resolve(schema: Schema) -> Schema:
    """Follows a link to a schema with a name."""
    while "$ref" in schema:
        schema = _FILE["schemas"][schema["$ref"].rpartition("/")[2]]
    return schema


def forms(body: Schema | None) -> list[Schema]:
    """Returns the forms of a body. Most calls have only one."""
    if body is None:
        return [{}]
    body = resolve(body)
    several = body.get("anyOf") or body.get("oneOf") or [body]
    return [resolve(one) for one in several]


def fields(schema: Schema) -> dict[str, Schema]:
    """Returns the fields of an object, also those that it inherits."""
    schema = resolve(schema)
    found = dict(schema.get("properties", {}))
    for base in schema.get("allOf", ()):
        found |= fields(base)
    for name in PERMISSIONS & found.keys():
        types = kinds(found[name])
        if "integer" in types:
            types[types.index("integer")] = "string"
            found[name] = {"type": types, "format": "permissions"}
    return found


class Samples:
    """Makes values that Discord would take.

    Each one differs from the one before, so that a test sees when a
    method mixes up two options.
    """

    def __init__(self) -> None:
        self._numbers = itertools.count(1)

    def make(self, schema: Schema, *, full: bool) -> Any:
        """Makes one value.

        Args:
            schema: What Discord wants.
            full: Whether an object has all its fields, and not only
                those that it must have.
        """
        schema = resolve(schema)
        forms = [
            form
            for names in ("oneOf", "anyOf", "allOf")
            for form in map(resolve, schema.get(names, ()))
            if form.get("type") != "null"
        ]
        values = [one["const"] for one in (schema, *forms) if "const" in one]
        if values := values or schema.get("enum"):
            return values[next(self._numbers) % len(values)]
        if forms:
            return self.make(forms[0], full=full)
        kind = kinds(schema)[0]
        if kind == "object":
            return self._make_object(schema, full=full)
        if kind == "array":
            count = max(1, schema.get("minItems", 0))
            return [
                self.make(schema["items"], full=full) for _ in range(count)
            ]
        return self._make_simple(schema, kind)

    def _make_object(self, schema: Schema, *, full: bool) -> dict[str, Any]:
        known = fields(schema)
        needed = {*schema.get("required", ())}
        # An object without any field says nothing. And where Discord
        # does not insist on an ID, the classes of Phobos do.
        wanted = (
            known if full or not needed else needed | (known.keys() & {"id"})
        )
        # A set has another order each time.
        result = {
            name: self.make(known[name], full=full) for name in sorted(wanted)
        }
        more = schema.get("additionalProperties")
        if isinstance(more, dict):
            result["1"] = self.make(more, full=full)
        return result

    def _make_simple(self, schema: Schema, kind: str) -> object:
        number = next(self._numbers)
        if kind == "boolean":
            return number % 2 == 0
        if kind != "string":
            lowest = schema.get("minimum", 0)
            highest = min(schema.get("maximum", lowest + 1000), lowest + 1000)
            return lowest + number % (highest - lowest + 1)
        texts = {
            "snowflake": str(123456789012345678 + number),
            "date-time": MOMENT,
            "permissions": str(1024 + number),
            "uri": f"https://example.com/{number}",
        }
        if schema.get("contentEncoding") == "binary":
            return f'{{"v": "{number}"}}'  # It can be a Lottie sticker.
        letters = f"x{number}".ljust(schema.get("minLength", 1), "x")
        return texts.get(schema.get("format", ""), letters)


def kinds(schema: Schema) -> list[str]:
    """Returns the types of a schema, null at the end."""
    kind = schema.get("type", [])
    listed = [kind] if isinstance(kind, str) else kind
    return sorted(listed, key=lambda one: one == "null")


def problems(value: Any, schema: Schema, where: str = "") -> Iterator[str]:
    """Finds everything in a value that Discord would refuse."""
    schema = resolve(schema)
    if options := schema.get("oneOf") or schema.get("anyOf"):
        found = [list(problems(value, one, where)) for one in options]
        if all(found):
            # The best form has the fewest problems.
            yield from min(found, key=len)
        return
    for base in schema.get("allOf", ()):
        yield from problems(value, base, where)
    if "const" in schema and value != schema["const"]:
        yield f"{where}: {value!r} is not {schema['const']!r}"
    # An empty list is a mistake of Discord. It forbids nothing.
    if schema.get("enum") and value not in schema["enum"]:
        yield f"{where}: {value!r} is none of {schema['enum']}"
    names = kinds(schema)
    if names and not any(_is(value, name) for name in names):
        yield f"{where}: {value!r} is no {' or '.join(names)}"
        return
    yield from _find_limits(value, schema, where)
    if isinstance(value, dict):
        yield from _check_fields(value, schema, where)
    if isinstance(value, list) and "items" in schema:
        for number, one in enumerate(value):
            yield from problems(one, schema["items"], f"{where}[{number}]")


def _is(value: Any, name: str) -> bool:
    # For Python, True is a number.
    if isinstance(value, bool):
        return name == "boolean"
    return isinstance(value, KINDS[name])


def _check_fields(
    value: dict[str, Any], schema: Schema, where: str
) -> Iterator[str]:
    known = fields(schema)
    more = schema.get("additionalProperties")
    for name in schema.get("required", ()):
        if name not in value:
            yield f"{where}.{name} is missing"
    for name, inner in value.items():
        if name in known:
            yield from problems(inner, known[name], f"{where}.{name}")
        elif isinstance(more, dict):
            yield from problems(inner, more, f"{where}.{name}")
        else:
            # Discord ignores it, so the client has a spelling mistake.
            yield f"{where}.{name}: Discord does not know this"


def _find_limits(value: Any, schema: Schema, where: str) -> Iterator[str]:
    size = value if isinstance(value, int | float) else None
    if isinstance(value, str | list | dict):
        size = len(value)
    kind = {str: "Length", list: "Items", dict: "Properties"}.get(type(value))
    lowest = schema.get(f"min{kind}" if kind else "minimum")
    highest = schema.get(f"max{kind}" if kind else "maximum")
    if size is None:
        return
    if (lowest is not None and size < lowest) or (
        highest is not None and size > highest
    ):
        yield f"{where}: {value!r} is not from {lowest} to {highest}"
    if isinstance(value, str):
        if not re.search(schema.get("pattern", ""), value):
            yield f"{where}: {value!r} does not fit the pattern"
        if schema.get("format") == "permissions" and not value.isdecimal():
            yield f"{where}: {value!r} are no permissions"
        if schema.get("format") == "date-time":
            moment = datetime.datetime.fromisoformat(value)
            if moment.tzinfo is None:
                yield f"{where}: {value!r} has no time zone"
    if isinstance(value, list) and schema.get("uniqueItems"):
        texts = [json.dumps(one, sort_keys=True) for one in value]
        if len(set(texts)) < len(texts):
            yield f"{where}: something is there twice"
