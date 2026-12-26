"""The comparison with Discord forgets nothing.

These tests are about the file that says which class stands for which
object, about what has no class, and about Discord's own examples.
"""

import msgspec
import pytest

from comparison import fake_pages
from phobos import events
from phobos import models

# Things without a class.


def test_a_class_that_left_the_file_is_reported(comparison) -> None:
    person = """
[classes.Person]
docs = ["resources/pet.mdx#Person Structure"]
api = ["PersonResponse"]
"""
    comparison.clones.map("\n", instead_of=person)

    text = comparison.mistake()

    assert fake_pages.lines(text, "Person Structure")
    assert fake_pages.lines(text, "PersonResponse")
    assert fake_pages.lines(text, "phobos.models.Person", "no entry")


def test_what_travels_to_discord_is_not_forgotten(comparison) -> None:
    _, text = comparison.run()
    assert "PetRequest" not in text

    comparison.clones.answers.append("PetRequest")
    assert fake_pages.lines(comparison.mistake(), "PetRequest")


def test_forgotten_things_are_grouped_by_page(comparison) -> None:
    comparison.clones.page(
        "topics/food.mdx",
        """
###### Food Structure

| Field | Type   | Description |
|-------|--------|-------------|
| name  | string | what it is  |

###### Food Kinds

| Name | Value |
|------|-------|
| FISH | 0     |

###### Taste

| Food | Good with |
|------|-----------|
| Fish | More fish |

###### Example Food

```json
{"name": "fish"}
```
""",
    )
    text = comparison.mistake()

    assert fake_pages.lines(text, "topics/food.mdx", "4")
    assert fake_pages.lines(text, "objects", "Food Structure")
    assert fake_pages.lines(text, "values", "Food Kinds")
    assert fake_pages.lines(text, "unknown", "Taste")
    assert fake_pages.lines(text, "examples", "Example Food")

    comparison.clones.map("""
        [skipped]
        "docs:topics/food.mdx" = "Phobos does not feed pets"
        """)
    code, text = comparison.run()
    assert code == 0, text


def test_a_row_that_does_not_fit_its_table_is_reported(comparison) -> None:
    comparison.clones.edit("| DOG | 2 | barks |", "| DOG | 2 |")

    assert fake_pages.lines(comparison.mistake(), "Pet Kinds", "cells")


# Types that only a person can read.


def test_a_type_that_cannot_be_read_is_not_silent(comparison) -> None:
    comparison.clones.edit(
        "| legs \\[1\\] | integer ", "| legs | a few numbers "
    )
    _, text = comparison.run()
    assert "Nothing is wrong" in text  # The API description knows it.
    assert fake_pages.lines(text, "Only one of the two", "Pet.legs")

    del comparison.clones.schemas["PetResponse"]["properties"]["legs"]
    assert fake_pages.lines(
        comparison.mistake(), "legs", "unread", "few numbers"
    )


# The file of objects.


def test_a_difference_needs_a_reason_and_a_cause(comparison) -> None:
    comparison.clones.map("""
        [classes.Pet.differences]
        legs = "Nobody counts them"
        """)
    pet = fake_pages.changed(fake_pages.Pet, without="legs")
    code, text = comparison.run(Pet=pet)
    assert code == 0, text

    _, text = comparison.run("--only=Pet", Pet=pet)
    assert fake_pages.lines(text, "Hidden", "Pet.legs (missing)")

    assert fake_pages.lines(
        comparison.mistake(), "Pet", "legs", "no longer needed"
    )

    comparison.clones.map(
        'legs = ""', instead_of='legs = "Nobody counts them"'
    )
    assert fake_pages.lines(comparison.mistake(Pet=pet), "legs", "reason")


@pytest.mark.parametrize(
    ("entry", "words"),
    [
        ("docs:resources/pet.mdx#Moods", ["no longer needed"]),
        ("docs:resources/pat.mdx", ["no longer needed"]),
        ("api:Bird*", ["no longer needed"]),
    ],
)
def test_a_skip_that_hides_nothing_is_reported(
    comparison, entry, words
) -> None:
    comparison.clones.map(f"""
        [skipped]
        "{entry}" = "Once upon a time"
        """)

    assert fake_pages.lines(comparison.mistake(), entry, *words)


def test_an_address_that_moved_is_reported(comparison) -> None:
    comparison.clones.edit("###### Moods", "###### Pet Moods")

    text = comparison.mistake()

    assert fake_pages.lines(
        text, "Mood", "resources/pet.mdx#Moods", "Did you mean"
    )


def test_two_equal_headings_need_a_longer_address(comparison) -> None:
    table = """
###### Response

| Field | Type   | Description |
|-------|--------|-------------|
| name  | string | a name      |
"""
    comparison.clones.add(f"\n## Get Pet\n{table}\n## Get Person\n{table}")
    comparison.clones.map("""
        [classes.Answer]
        docs = ["resources/pet.mdx#Response"]
        """)

    class Answer(models.Model, frozen=True, kw_only=True):
        name: str = ""

    text = comparison.mistake(Answer=Answer)
    assert fake_pages.lines(
        text, "Get Pet > Response", "Get Person > Response"
    )

    comparison.clones.map(
        '#Get Pet > Response", "resources/pet.mdx#Get Person > Response"',
        instead_of='#Response"',
    )
    code, text = comparison.run(Answer=Answer)
    assert code == 0, text


def test_the_number_of_a_heading_tells_two_tables_apart(comparison) -> None:
    comparison.clones.add("""
        ###### Leash

        | Field | Type | Description |
        |-------|------|-------------|
        | long  | integer | in mm |

        | Field | Type | Description |
        |-------|------|-------------|
        | short | integer | in mm |
        """)
    comparison.clones.map("""
        [classes.Leash]
        docs = ["resources/pet.mdx#Leash (2)"]

        [skipped]
        "docs:resources/pet.mdx#Leash (1)" = "Nobody needs a long one"
        """)

    class Leash(models.Model, frozen=True, kw_only=True):
        short: int = 0

    code, text = comparison.run(Leash=Leash)

    assert code == 0, text


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ('[classes.Bird]\ndocs = ["resources/pet.mdx#Moods"]', ["Bird"]),
        ('[classes.Pet2]\ndoc = ["x"]', ["doc"]),
        ('[classes.Mood.differences]\n"" = 5', ["str"]),
    ],
)
def test_a_wrong_file_is_a_clear_error(comparison, text, words) -> None:
    comparison.clones.map(text)

    assert fake_pages.lines(comparison.mistake(), *words)


# Examples.


def test_an_example_with_an_unknown_key_is_reported(comparison) -> None:
    comparison.clones.edit('  "legs": 4\n', '  "legs": 4,\n  "ears": 2\n')

    assert fake_pages.lines(
        comparison.mistake(), "ears", "missing", "Example Pet"
    )


def test_an_example_may_have_comments_and_a_frame(comparison) -> None:
    comparison.clones.add("""
        ###### Example Event

        ```jsonc
        {
          "d": {  // The pet itself, see "http://pets"
            "id": "5", "name": "// no comment", "tail": 1,
          }
        }
        ```
        """)
    address = "resources/pet.mdx#Example Event -> d"
    comparison.clones.map(
        f'examples = ["{address}", "resources/pet.mdx#Example Pet"]',
        instead_of='examples = ["resources/pet.mdx#Example Pet"]',
    )

    (line,) = fake_pages.lines(comparison.mistake(), "Example Event")

    assert "tail" in line


def test_a_way_into_an_example_that_leads_nowhere(comparison) -> None:
    comparison.clones.map(
        '#Example Pet -> friends.1"', instead_of='#Example Pet"'
    )

    assert fake_pages.lines(comparison.mistake(), "nothing at", "friends.1")


def test_an_example_that_is_no_json_needs_a_reason(comparison) -> None:
    comparison.clones.edit('"legs": 4', '"legs": ...')

    assert fake_pages.lines(
        comparison.mistake(), "Example Pet", "not valid JSON"
    )


# Working on a few classes.


def test_only_looks_at_the_named_classes(comparison) -> None:
    pet = fake_pages.changed(fake_pages.Pet, without="legs")

    code, text = comparison.run("--only=Person,Mood", Pet=pet)
    assert code == 0, text

    assert fake_pages.lines(comparison.mistake("--only=Pet", Pet=pet), "legs")
    assert fake_pages.lines(comparison.mistake("--only=Pat"), "Pat")


# One object has one class.


def test_two_classes_cannot_stand_for_the_same_object(comparison) -> None:
    """Usually somebody copied an entry and forgot to change a line."""
    comparison.clones.map(
        'docs = ["resources/pet.mdx#Pet Kinds", "resources/pet.mdx#Moods"]\n',
        instead_of='docs = ["resources/pet.mdx#Pet Kinds"]\n',
    )

    text = comparison.mistake()

    (line,) = fake_pages.lines(text, "docs:resources/pet.mdx#Moods", "both")
    assert "PetKind" in line
    assert "Mood" in line
    assert "partial_of" in line


def test_an_event_may_stand_for_the_object_of_a_model(
    comparison, monkeypatch
) -> None:
    class PetCreate(fake_pages.Pet, frozen=True, kw_only=True):
        """An event with every field of a pet."""

    monkeypatch.setattr(events, "PetCreate", PetCreate, raising=False)
    comparison.clones.map("""
        [classes."events.PetCreate"]
        docs = ["resources/pet.mdx#Pet Structure"]
        """)

    code, text = comparison.run()

    assert code == 0, text


def test_events_may_share_an_object(comparison, monkeypatch) -> None:
    comparison.clones.add("""
        ###### Pet Event Fields

        | Field  | Type      | Description |
        | ------ | --------- | ----------- |
        | pet_id | snowflake | which pet   |
        """)
    for name in ("PetWake", "PetSleep"):
        fields = [("pet_id", models.Snowflake)]
        event = msgspec.defstruct(name, fields, bases=(models.Model,))
        monkeypatch.setattr(events, name, event, raising=False)
        comparison.clones.map(f"""
            [classes."events.{name}"]
            docs = ["resources/pet.mdx#Pet Event Fields"]
            """)

    code, text = comparison.run()

    assert code == 0, text


def test_what_a_part_leaves_out_is_shown(comparison) -> None:
    """Nobody else would notice a field that is left out by mistake."""

    class PetName(models.Model, frozen=True, kw_only=True):
        id: models.Snowflake
        name: str = ""
        kind: fake_pages.PetKind = fake_pages.PetKind.CAT

    comparison.clones.map("""
        [classes.PetName]
        partial_of = ["resources/pet.mdx#Pet Structure"]
        """)

    code, text = comparison.run("--only=PetName", PetName=PetName)

    assert code == 0, text
    assert fake_pages.lines(
        text,
        "Left out on purpose",
        "PetName: mood, owner, friends, born_at, token, legs",
    )


def test_a_name_that_is_not_the_one_in_json_is_shown(comparison) -> None:
    """The values fit, so only a person can see that the name is wrong."""

    class Person(fake_pages.Person, frozen=True, kw_only=True):
        nickname: str | None = None
        from_: int = msgspec.field(default=0, name="from")
        surname: str | None = msgspec.field(default=None, name="family")

    comparison.clones.edit(
        "| nickname? | ?string | their name |",
        "| nickname? | ?string | their name |\n"
        "| from? | integer | where |\n"
        "| family? | ?string | another name |",
    )
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(Person | None, None),
        friends=(tuple[Person, ...], ()),
    )

    code, text = comparison.run("--only=Person", Person=Person, Pet=pet)

    assert code == 0, text
    (line,) = fake_pages.lines(text, "Another name in Python")
    assert "Person.surname is 'family'" in line
    assert "from_" not in line


# `--only` says the same as the whole report.


def test_only_shows_what_another_class_found(comparison) -> None:
    """A pet comes with a person, and that person loses its tail."""
    comparison.clones.schemas["ShortPersonResponse"] = {
        "type": "object",
        "required": ["id"],
        "properties": {
            "id": {"$ref": "#/components/schemas/SnowflakeType"},
            "tail": {"type": "string"},
        },
    }
    pet = comparison.clones.schemas["PetResponse"]["properties"]
    pet["owner"] = {"$ref": "#/components/schemas/ShortPersonResponse"}
    comparison.clones.map("""
        [skipped]
        "api:ShortPersonResponse" = "A person with fewer fields"
        """)
    assert fake_pages.lines(comparison.mistake(), "tail", "missing")

    text = comparison.mistake("--only=Person")

    assert fake_pages.problems(text) == {("tail", "missing")}


def test_only_shows_a_class_that_a_broken_one_breaks(comparison) -> None:
    """The cause has a line too, but nobody would see it here."""
    person = fake_pages.changed(fake_pages.Person, id=bool)
    pet = fake_pages.changed(fake_pages.Pet, owner=(person | None, None))

    text = comparison.mistake("--only=Pet", Person=person, Pet=pet)

    assert fake_pages.lines(text, "owner", "refused", "at owner.id")


def test_only_is_quiet_about_the_mistakes_of_others(comparison) -> None:
    pet = fake_pages.changed(fake_pages.Pet, without="legs")

    code, text = comparison.run("--only=Person", Pet=pet)

    assert code == 0, text


# A page that is written badly.


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("\n| tail? | string | wags |\n", "the row 'tail?' is in no table"),
        ('\n```json\n{"id": "1"}\n', "never ends"),
    ],
)
def test_lines_that_belong_to_nothing_are_reported(
    comparison, text, words
) -> None:
    comparison.clones.add(text)

    assert fake_pages.lines(comparison.mistake(), "resources/pet.mdx", words)
