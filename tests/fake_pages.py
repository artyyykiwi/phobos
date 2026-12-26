"""A tiny made-up Discord about pets, and the classes that fit it.

`tools/compare_models` reads Discord's documentation and API
description. The tests must run offline and must not copy Discord's
texts, so everything here is invented.
"""

import datetime
import enum
import json
import pathlib
import re
import textwrap
from typing import Any, Self, override

import msgspec

from compare_models import command
from phobos import events
from phobos import models

PET_LINK = "/developers/resources/pet#"
PET_PAGE = r"""
---
title: Pet Resource
---

### Pet Object

<ManualAnchor id="pet-object-pet-structure" />
###### Pet Structure

| Field | Type | Description |
| --- | --- | --- |
| id | snowflake | the pet's ID |
| name\* | string | its name |
| kind | integer | the [kind of pet](PET#pet-object-kinds) |
| mood? | integer | [moods](PET#pet-object-moods) as bits |
| owner? | ?[person](PET#person-object) object | who feeds it |
| friends | array of [person](PET#person-object) objects | who likes it |
| born_at | ?ISO8601 timestamp | its birthday |
| token? | string | the key to its door |
| legs \[1\] | integer | how many legs |

\* Up to 20 characters.

<ManualAnchor id="pet-object-kinds" />
###### Pet Kinds

| Type | Value | Description |
| --- | --- | --- |
| CAT | 1 | purrs |
| DOG | 2 | barks |

<ManualAnchor id="pet-object-moods" />
###### Moods

| Flag | Value |
| --- | --- |
| HAPPY | `1 << 0` |
| SLEEPY | `1 << 1` |

###### Example Pet

```json
{
  "id": "1",
  "name": "Tom",
  "kind": 1,
  "friends": [{"id": "2", "nickname": null}],
  "born_at": "2020-01-01T00:00:00+00:00",
  "legs": 4
}
```

### Person Object

###### Person Structure

| Field | Type | Description |
| --- | --- | --- |
| id | snowflake | their ID |
| nickname? | ?string | their name |

## Modify Pet

###### JSON Params

| Field | Type | Description |
| --- | --- | --- |
| name | string | the new name |
""".replace("PET#", PET_LINK)

OBJECTS = """
[classes.Pet]
docs = ["resources/pet.mdx#Pet Structure"]
api = ["PetResponse"]
examples = ["resources/pet.mdx#Example Pet"]

[classes.Person]
docs = ["resources/pet.mdx#Person Structure"]
api = ["PersonResponse"]

[classes.PetKind]
docs = ["resources/pet.mdx#Pet Kinds"]
api = ["PetKinds"]

[classes.Mood]
docs = ["resources/pet.mdx#Moods"]
"""


class PetKind(models.OpenEnum):
    CAT = 1
    DOG = 2


class OpenText(enum.StrEnum):
    """The base of an enum with values that are text."""

    @classmethod
    @override
    def _missing_(cls, value: object) -> Self:
        text = str(value)
        member = str.__new__(cls, text)
        member._value_ = text
        return member


class Mood(enum.IntFlag):
    HAPPY = 1 << 0
    SLEEPY = 1 << 1


class Person(models.Model, frozen=True, kw_only=True):
    id: models.Snowflake
    nickname: str | None = None


class Stranger(models.Model, frozen=True, kw_only=True):
    """Loads everything that a Person loads."""

    id: models.Snowflake | None = None
    nickname: str | None = None


class Pet(models.Model, frozen=True, kw_only=True):
    id: models.Snowflake
    name: str = ""
    kind: PetKind = PetKind.CAT
    mood: Mood = Mood(0)
    owner: Person | None = None
    friends: tuple[Person, ...] = ()
    born_at: datetime.datetime | None = None
    token: models.Secret | None = None
    legs: int = 0


def changed(
    kind: type[msgspec.Struct], /, *, without: str = "", **fields: Any
) -> type[msgspec.Struct]:
    """Returns the same class with other fields.

    Args:
        kind: The class to copy.
        without: A field to leave out.
        fields: The type and the default of a field, or only its type.
    """
    kept: dict[str, Any] = {}
    for field in msgspec.structs.fields(kind):
        required = field.default is msgspec.NODEFAULT
        kept[field.name] = (
            (field.type,) if required else (field.type, field.default)
        )
    kept |= {
        name: value if isinstance(value, tuple) else (value,)
        for name, value in fields.items()
    }
    kept.pop(without, None)
    return msgspec.defstruct(
        kind.__name__,
        [(name, *parts) for name, parts in kept.items()],
        bases=(models.Model,),
        frozen=True,
        kw_only=True,
    )


def schemas() -> dict[str, Any]:
    """The same pets, in the form of the API description."""

    def link(name: str) -> dict[str, Any]:
        return {"$ref": f"#/components/schemas/{name}"}

    return {
        "SnowflakeType": {"type": "string", "format": "snowflake"},
        "PetKinds": {
            "type": "integer",
            "oneOf": [
                {"title": "CAT", "const": 1},
                {"title": "DOG", "const": 2},
            ],
        },
        "PersonResponse": {
            "type": "object",
            "required": ["id"],
            "properties": {
                "id": link("SnowflakeType"),
                "nickname": {"type": ["string", "null"]},
            },
        },
        "PetResponse": {
            "type": "object",
            "required": ["id", "name", "kind", "friends", "born_at", "legs"],
            "properties": {
                "id": link("SnowflakeType"),
                "name": {"type": "string"},
                "kind": link("PetKinds"),
                "mood": {"type": "integer"},
                "owner": {"oneOf": [{"type": "null"}, link("PersonResponse")]},
                "friends": {"type": "array", "items": link("PersonResponse")},
                "born_at": {
                    "type": ["string", "null"],
                    "format": "date-time",
                },
                "token": {"type": "string"},
                "legs": {"type": "integer"},
            },
        },
        "PetRequest": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
        },
    }


class Clones:
    """The two folders that the script reads."""

    def __init__(self, folder: pathlib.Path) -> None:
        self.docs = folder / "docs"
        self.api = folder / "api"
        self.objects = folder / "discord_objects.toml"
        self.schemas = schemas()
        self.answers = ["PetResponse"]
        self.objects.write_text(OBJECTS)
        self.page("resources/pet.mdx", PET_PAGE)

    def page(self, name: str, text: str) -> None:
        """Writes one page of the documentation."""
        path = self.docs / "developers" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def edit(self, old: str, new: str) -> None:
        """Changes the page about pets."""
        old, new = (text.replace("PET#", PET_LINK) for text in (old, new))
        before = self._read_pets()
        assert old in before
        self.page("resources/pet.mdx", before.replace(old, new))

    def add(self, text: str) -> None:
        """Adds text to the page about pets."""
        text = textwrap.dedent(text).replace("PET#", PET_LINK)
        self.page("resources/pet.mdx", self._read_pets() + text)

    def _read_pets(self) -> str:
        path = self.docs / "developers" / "resources" / "pet.mdx"
        return path.read_text()

    def map(self, text: str, *, instead_of: str = "") -> None:
        """Adds lines to the file of objects, or replaces some."""
        before = self.objects.read_text()
        assert instead_of in before
        if instead_of:
            self.objects.write_text(before.replace(instead_of, text))
        else:
            self.objects.write_text(before + textwrap.dedent(text))

    def save(self) -> None:
        """Writes the API description."""

        def content(name: str) -> dict[str, Any]:
            schema = {"$ref": f"#/components/schemas/{name}"}
            return {"content": {"application/json": {"schema": schema}}}

        paths = {
            f"/{name}": {
                "get": {
                    "requestBody": content("PetRequest"),
                    "responses": {"200": content(name)},
                }
            }
            for name in self.answers
        }
        folder = self.api / "specs"
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(
            {"paths": paths, "components": {"schemas": self.schemas}}
        )
        (folder / "openapi.json").write_text(text)


CLASSES = {
    "Pet": Pet,
    "Person": Person,
    "PetKind": PetKind,
    "Mood": Mood,
}


class Comparison:
    """Runs the script the way a person does."""

    def __init__(self, clones, monkeypatch, capsys) -> None:
        self.clones = clones
        self._patch = monkeypatch
        self._capsys = capsys

    def run(self, *arguments: str, **classes: Any) -> tuple[int, str]:
        """Compares, with some classes replaced."""
        known = CLASSES | classes
        for name, kind in known.items():
            self._patch.setattr(models, name, kind, raising=False)
        self._patch.setattr(models, "__all__", list(known))
        self._patch.setattr(events, "__all__", [])
        self.clones.save()
        code = command.main(
            [
                f"--docs={self.clones.docs}",
                f"--api={self.clones.api}",
                f"--objects={self.clones.objects}",
                *arguments,
            ]
        )
        return code, self._capsys.readouterr().out

    def mistake(self, *arguments: str, **classes: Any) -> str:
        """Compares, and expects that something is wrong."""
        code, text = self.run(*arguments, **classes)
        assert code == 1, text
        return text

    def pet(self, *, without: str = "", **fields: Any) -> str:
        """Compares with a changed `Pet`, and expects a mistake."""
        kind = changed(Pet, without=without, **fields)
        return self.mistake(Pet=kind)


def problems(text: str) -> set[tuple[str, str]]:
    """Returns each field in a report, and the word for its problem."""
    return set(re.findall(r"^  (\S.*?) +(\w+(?: \w+)?)  +\S.*\[", text, re.M))


def lines(text: str, *words: str) -> list[str]:
    """Returns the lines that have all these words."""
    return [
        line for line in text.splitlines() if all(w in line for w in words)
    ]
