"""The comparison with Discord notices each kind of mistake in a class.

Every test starts from classes that fit a made-up Discord, plants one
mistake, and reads the line that a person would see.
"""

import datetime
from typing import Any

import msgspec
import pytest

from comparison import fake_pages
from phobos import events
from phobos import models
from phobos import permissions as permissions_lib


def test_classes_that_fit_are_fine(comparison) -> None:
    code, text = comparison.run()

    assert code == 0, text
    assert "Nothing is wrong" in text
    assert "Classes compared: 4" in text


def test_a_missing_field_is_reported_once(comparison) -> None:
    text = comparison.pet(without="legs")

    (line,) = fake_pages.lines(text, "legs")
    assert "missing" in line
    assert "integer" in line


def test_a_field_that_only_the_api_knows_is_missing(comparison) -> None:
    pet = comparison.clones.schemas["PetResponse"]
    pet["properties"]["tail"] = {"type": "string"}

    assert fake_pages.lines(
        comparison.mistake(), "tail", "missing", "api:PetResponse"
    )


def test_a_field_that_discord_does_not_know_is_reported(comparison) -> None:
    text = comparison.pet(wings=(int, 0))

    assert fake_pages.lines(text, "wings", "invented")


def test_a_wrong_json_name_is_missing_and_invented(comparison) -> None:
    text = comparison.pet(without="legs", leg=(int, 0))

    assert fake_pages.lines(text, "legs", "missing")
    assert fake_pages.lines(text, "leg ", "invented")


@pytest.mark.parametrize(
    ("field", "kind", "word"),
    [
        ("id", str, "plain"),
        ("born_at", (str | None, None), "plain"),
        ("kind", (int, 0), "plain"),
        ("mood", (int, 0), "plain"),
        ("token", (str | None, None), "secret"),
        ("legs", (str, ""), "refused"),
        ("legs", (models.Snowflake | None, None), "plain"),
        ("legs", (datetime.datetime | None, None), "plain"),
        ("name", (int, 0), "refused"),
        ("friends", (fake_pages.Person | None, None), "refused"),
        ("friends", (dict[str, fake_pages.Person], {}), "refused"),
        ("owner", (tuple[fake_pages.Person, ...] | None, None), "refused"),
        ("owner", (fake_pages.Stranger | None, None), "wrong class"),
        ("friends", (tuple[fake_pages.Stranger, ...], ()), "wrong class"),
        ("owner", (dict[str, Any] | None, None), "wrong class"),
        ("kind", (fake_pages.Mood, fake_pages.Mood(0)), "wrong class"),
        ("born_at", (datetime.datetime, datetime.datetime.min), "null"),
        ("mood", fake_pages.Mood, "required"),
        ("legs", (float, 0.0), "plain"),
        ("legs", (Any, 0), "plain"),
        ("friends", (tuple[Any, ...], ()), "plain"),
    ],
)
def test_a_wrong_type_is_reported(comparison, field, kind, word) -> None:
    text = comparison.pet(**{field: kind})

    assert (field, word) in fake_pages.problems(text), text
    others = {"id", "born_at", "kind", "mood", "legs", "name", "friends"}
    for other in others - {field}:
        assert not fake_pages.lines(text, f"  {other} "), text


def test_two_fields_that_changed_places_are_reported(comparison) -> None:
    class Collar(models.Model, frozen=True, kw_only=True):
        width: int = msgspec.field(default=0, name="length")
        length: int = msgspec.field(default=0, name="width")

    comparison.clones.add("""
        ###### Collar Structure

        | Field  | Type    | Description |
        |--------|---------|-------------|
        | width  | integer | in mm       |
        | length | integer | in mm       |
        """)
    comparison.clones.map("""
        [classes.Collar]
        docs = ["resources/pet.mdx#Collar Structure"]
        """)

    text = comparison.mistake(Collar=Collar)

    assert fake_pages.lines(text, "attribute width", "wrong name")
    assert fake_pages.lines(text, "attribute length", "wrong name")


def test_a_wrong_field_does_not_hide_the_others(comparison) -> None:
    comparison.clones.map("""
        [classes.Pet.differences]
        id = "Pets have no ID here"
        """)
    pet = fake_pages.changed(fake_pages.Pet, id=bool, legs=(str, ""))

    text = comparison.mistake(Pet=pet)

    assert fake_pages.lines(text, "legs", "refused", "docs:")
    assert not fake_pages.lines(text, "  id ")


def test_a_mistake_in_a_nested_class_has_one_line(comparison) -> None:
    person = fake_pages.changed(fake_pages.Person, id=bool)
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(person | None, None),
        friends=(tuple[person, ...], ()),
    )

    text = comparison.mistake(Person=person, Pet=pet)

    assert fake_pages.problems(text) == {("id", "refused")}
    assert fake_pages.lines(text, "Person (1)")


def test_a_mistake_in_a_nested_example_has_one_line(comparison) -> None:
    person = fake_pages.changed(fake_pages.Person, nickname=(str, ""))
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(person | None, None),
        friends=(tuple[person, ...], ()),
    )

    text = comparison.mistake(Person=person, Pet=pet)

    assert fake_pages.problems(text) == {("nickname", "null")}


def test_a_value_must_look_the_same_when_written_again(comparison) -> None:
    class Forgetful(models.Snowflake):
        def to_json(self) -> str:
            return "0"

    text = comparison.pet(id=Forgetful)

    assert fake_pages.problems(text) == {("id", "lost")}


def test_a_mistake_in_a_base_class_has_one_line(comparison) -> None:
    comparison.clones.map("""
        [classes.Puppy]
        docs = ["resources/pet.mdx#Pet Structure"]
        """)
    pet = fake_pages.changed(fake_pages.Pet, without="mood", legs=(float, 0.0))
    puppy = msgspec.defstruct(
        "Puppy", [], bases=(pet,), frozen=True, kw_only=True
    )

    text = comparison.mistake(Pet=pet, Puppy=puppy)

    assert fake_pages.lines(text, "Pet (2)")
    assert not fake_pages.lines(text, "Puppy")


@pytest.mark.parametrize("kind", [models.Snowflake | str, object, "Nowhere"])
def test_a_type_that_msgspec_cannot_use_is_reported(comparison, kind) -> None:
    text = comparison.pet(name=kind)

    (line,) = fake_pages.lines(text, "msgspec cannot use it")
    assert "refused" in line
    assert fake_pages.lines(text, "Pet (1)")


def test_a_class_with_a_broken_part_is_not_fine(comparison) -> None:
    """The class that was asked for could not be checked at all."""
    person = fake_pages.changed(
        fake_pages.Person, nickname=models.Snowflake | str
    )
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(person | None, None),
        friends=(tuple[person, ...], ()),
    )

    text = comparison.mistake("--only=Pet", Person=person, Pet=pet)

    assert fake_pages.problems(text) == {("nickname", "refused")}


def test_a_difference_in_a_broken_class_is_not_old(comparison) -> None:
    comparison.clones.map("""
        [classes.Pet.differences]
        legs = "Nobody counts them"
        """)

    text = comparison.pet(without="legs", name=object)

    assert fake_pages.problems(text) == {("name", "refused")}
    assert not fake_pages.lines(text, "no longer needed")


def test_a_field_never_holds_an_event(comparison, monkeypatch) -> None:
    moved = fake_pages.changed(fake_pages.Person)
    monkeypatch.setattr(events, "PersonMoved", moved, raising=False)
    comparison.clones.map("""
        [classes."events.PersonMoved"]
        docs = ["resources/pet.mdx#Person Structure"]
        api = ["PersonResponse"]
        """)

    text = comparison.pet(owner=(moved | None, None))

    assert fake_pages.problems(text) == {("owner", "wrong class")}


def test_permissions_and_ids_as_keys_need_their_types(comparison) -> None:
    comparison.clones.add("""
        ###### House Structure

        | Field       | Type   | Description |
        |-------------|--------|-------------|
        | permissions | string | what is allowed |
        | pets | Map of Snowflakes to [person](PET#person-object) | who |
        """)
    comparison.clones.map("""
        [classes.House]
        docs = ["resources/pet.mdx#House Structure"]
        """)

    class House(models.Model, frozen=True, kw_only=True):
        permissions: permissions_lib.Permissions | None = None
        pets: dict[models.Snowflake, fake_pages.Person] | None = None

    code, text = comparison.run(House=House)
    assert code == 0, text

    house = fake_pages.changed(
        House,
        permissions=(str | None, None),
        pets=(dict[str, fake_pages.Person], {}),
    )
    text = comparison.mistake(House=house)
    assert fake_pages.problems(text) == {
        ("permissions", "plain"),
        ("pets", "plain"),
    }


def test_the_documentation_explains_the_api_description(comparison) -> None:
    """The API calls bits in a text only a string."""
    comparison.clones.edit("| mood? | integer |", "| mood? | string |")
    pet = comparison.clones.schemas["PetResponse"]
    pet["properties"]["mood"] = {"type": "string"}

    code, text = comparison.run()

    assert code == 0, text


def test_tables_can_be_forms_of_one_object(comparison) -> None:
    comparison.clones.add("""
        ###### Cat Toy Structure

        | Field | Type    | Description |
        |-------|---------|-------------|
        | id    | snowflake | its ID    |
        | mouse | string  | its name    |

        ###### Dog Toy Structure

        | Field | Type    | Description |
        |-------|---------|-------------|
        | id    | snowflake | its ID    |
        | bone  | string  | its name    |

        ###### Toy Extra Fields

        | Field | Type    | Description |
        |-------|---------|-------------|
        | price | integer | in cents    |
        """)
    comparison.clones.map("""
        [classes.Toy]
        docs = [
            "resources/pet.mdx#Cat Toy Structure",
            "resources/pet.mdx#Dog Toy Structure",
            "resources/pet.mdx#Toy Extra Fields",
        ]
        """)

    class Toy(models.Model, frozen=True, kw_only=True):
        id: models.Snowflake
        price: int
        mouse: str
        bone: str | None = None

    text = comparison.mistake(Toy=Toy)

    (line,) = fake_pages.lines(text, "required", "Dog Toy")
    assert "mouse" in line
    assert not fake_pages.lines(text, "price")


def test_a_part_of_an_object_may_leave_out_fields(comparison) -> None:
    comparison.clones.map("""
        [classes.PetName]
        partial_of = ["resources/pet.mdx#Pet Structure"]
        """)

    class PetName(models.Model, frozen=True, kw_only=True):
        id: models.Snowflake
        name: str = ""

    code, text = comparison.run(PetName=PetName)
    assert code == 0, text

    wrong = fake_pages.changed(PetName, name=(int, 0), wings=(int, 0))
    text = comparison.mistake(PetName=wrong)
    assert fake_pages.lines(text, "name", "refused")
    assert fake_pages.lines(text, "wings", "invented")


def test_null_can_mean_yes(comparison) -> None:
    comparison.clones.add("""
        ###### Tags Structure

        | Field   | Type | Description                  |
        |---------|------|------------------------------|
        | is_boss? | null | whether this is the boss    |
        """)
    comparison.clones.map("""
        [classes.Tags]
        docs = ["resources/pet.mdx#Tags Structure"]
        """)

    class Tags(models.Model, frozen=True, kw_only=True):
        is_boss: None = None

    text = comparison.mistake(Tags=Tags)
    assert fake_pages.lines(text, "is_boss", "lost", "null to say yes")

    tags = fake_pages.changed(
        Tags, is_boss=(None | msgspec.UnsetType, msgspec.UNSET)
    )
    code, text = comparison.run(Tags=tags)
    assert code == 0, text


def test_a_tag_is_a_field_too(comparison) -> None:
    comparison.clones.add("""
        ###### Ball Structure

        | Field | Type    | Description    |
        |-------|---------|----------------|
        | type  | integer | `7` for a ball |
        | size  | integer | in mm          |
        """)
    comparison.clones.map("""
        [classes.Ball]
        docs = ["resources/pet.mdx#Ball Structure"]
        """)

    class Ball(models.Model, frozen=True, tag_field="type", tag=7):
        size: int = 0

    class Cube(models.Model, frozen=True, tag_field="type", tag=8):
        size: int = 0

    code, text = comparison.run(Ball=Ball)
    assert code == 0, text
    assert fake_pages.lines(comparison.mistake(Ball=Cube), "type", "refused")


def test_a_nested_value_that_disappears_is_reported(comparison) -> None:
    comparison.clones.add("""
        ### Collar Object

        ###### Collar Structure

        | Field | Type | Description |
        |-------|------|-------------|
        | bell  | [bell](/developers/resources/pet#bell-object) | rings |

        ### Bell Object

        ###### Bell Structure

        | Field | Type    | Description |
        |-------|---------|-------------|
        | size  | integer | in mm       |
        | sound | string  | ding        |
        """)
    comparison.clones.map("""
        [classes.Collar]
        docs = ["resources/pet.mdx#Collar Structure"]

        [skipped]
        "docs:resources/pet.mdx#Bell Structure" = "To see the walk go deeper"
        """)

    class Bell(models.Model, frozen=True, kw_only=True):
        size: int = 0

    class Collar(models.Model, frozen=True, kw_only=True):
        bell: Bell | None = None

    text = comparison.mistake(Collar=Collar)

    assert fake_pages.lines(text, "Bell (1)")
    assert fake_pages.lines(text, "sound", "missing", "Bell Structure")


def test_a_class_that_refuses_new_fields_is_reported(comparison) -> None:
    class Person(fake_pages.Person, forbid_unknown_fields=True):
        pass

    text = comparison.mistake(Person=Person)

    assert fake_pages.lines(text, "new field")


def test_milliseconds_are_not_a_date(comparison) -> None:
    comparison.clones.edit("how many legs", "Unix time (in seconds) of legs")
    kind = (datetime.datetime | None, None)
    pet = fake_pages.changed(fake_pages.Pet, legs=kind)
    del comparison.clones.schemas["PetResponse"]["properties"]["legs"]
    code, text = comparison.run(Pet=pet)
    assert code == 0, text

    comparison.clones.edit("in seconds", "in milliseconds")
    assert fake_pages.lines(comparison.mistake(Pet=pet), "legs", "plain")


def test_the_address_of_a_webhook_is_a_secret(comparison) -> None:
    comparison.clones.add("""
        ###### Webhook Structure

        | Field | Type   | Description |
        |-------|--------|-------------|
        | url   | string | where       |
        """)
    comparison.clones.map("""
        [classes.Webhook]
        docs = ["resources/pet.mdx#Webhook Structure"]
        """)

    class Webhook(models.Model, frozen=True, kw_only=True):
        url: str | None = None

    assert fake_pages.lines(
        comparison.mistake(Webhook=Webhook), "url", "secret"
    )
