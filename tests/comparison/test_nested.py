"""The comparison with Discord looks into lists, maps and objects."""

from collections.abc import Mapping
from typing import Annotated

import msgspec
import pytest

from compare_models import report
from comparison import fake_pages
from phobos import models

BOWL = """
###### Bowl Structure

| Field | Type | Description |
| --- | --- | --- |
"""
BOWL_ENTRY = """
[classes.Bowl]
docs = ["resources/pet.mdx#Bowl Structure"]
"""


def bowl(comparison, *rows: str) -> None:
    """Adds an object with these fields."""
    comparison.clones.add(BOWL + "\n".join(rows))
    comparison.clones.map(BOWL_ENTRY)


# Lists.


@pytest.mark.parametrize(
    ("length", "words"),
    [
        (msgspec.Meta(max_length=1), "length <= 1"),
        (msgspec.Meta(min_length=1), "length >= 1"),
    ],
)
def test_a_list_can_have_no_items_and_many(comparison, length, words) -> None:
    kind = Annotated[tuple[fake_pages.Person, ...], length]

    text = comparison.pet(friends=(kind, msgspec.UNSET))

    assert fake_pages.lines(text, "friends", "refused", words, "Structure]")


def test_a_list_that_can_only_have_one_item_is_reported(comparison) -> None:
    """`tuple[X]` looks like a list, and means exactly one X."""
    text = comparison.pet(friends=(tuple[fake_pages.Person], ()))

    assert ("friends", "refused") in fake_pages.problems(text), text


# Maps.


@pytest.mark.parametrize(
    ("words", "explanation", "kind", "wanted"),
    [
        (
            "dictionary with keys of [kinds](PET#pet-object-kinds)",
            "The value for each key is a [person](PET#person-object)",
            fake_pages.PetKind,
            "PetKind (docs:resources/pet.mdx#Pet Kinds) as the key",
        ),
        (
            "Map of Snowflakes to [person](PET#person-object) objects",
            "who eats",
            models.Snowflake,
            "Snowflake as the key",
        ),
    ],
)
def test_the_keys_of_a_map_need_their_type(
    comparison, words, explanation, kind, wanted
) -> None:
    bowl(comparison, f"| eaters | {words} | {explanation} |")

    class Bowl(models.Model, frozen=True, kw_only=True):
        eaters: Mapping[kind, fake_pages.Person] = {}

    code, text = comparison.run(Bowl=Bowl)
    assert code == 0, text

    for wrong in (str, fake_pages.Mood):
        plain = fake_pages.changed(
            Bowl, eaters=(Mapping[wrong, fake_pages.Person], {})
        )
        assert fake_pages.lines(
            comparison.mistake(Bowl=plain), "eaters", wanted
        )


def test_translations_have_languages_as_keys(comparison) -> None:
    comparison.clones.add("""
        ###### Locales

        | Locale | Language Name |
        | ------ | ------------- |
        | en-GB  | English, UK   |
        | de     | German        |
        """)
    comparison.clones.map("""
        [classes.Locale]
        docs = ["resources/pet.mdx#Locales"]
        """)
    bowl(
        comparison,
        "| names? | ?dictionary with keys in [locales](PET#locales) | x |",
    )

    class Locale(fake_pages.OpenText):
        ENGLISH_UK = "en-GB"
        DE = "de"

    class Bowl(models.Model, frozen=True, kw_only=True):
        names: Mapping[Locale, str] | None = None

    code, text = comparison.run(Bowl=Bowl, Locale=Locale)
    assert code == 0, text

    plain = fake_pages.changed(Bowl, names=(Mapping[str, str] | None, None))
    text = comparison.mistake(Bowl=plain, Locale=Locale)
    assert fake_pages.problems(text) == {("names", "plain")}


def test_the_documentation_knows_the_keys_that_the_api_does_not(
    comparison,
) -> None:
    """And only the API description knows the values here."""
    bowl(
        comparison,
        "| eaters | dictionary with keys of [kinds](PET#pet-object-kinds) "
        "| who eats |",
    )
    comparison.clones.map(
        BOWL_ENTRY + 'api = ["BowlResponse"]\n', instead_of=BOWL_ENTRY
    )
    comparison.clones.answers.append("BowlResponse")
    comparison.clones.schemas["BowlResponse"] = {
        "type": "object",
        "properties": {
            "eaters": {
                "type": "object",
                "additionalProperties": {"type": "integer"},
            }
        },
    }

    class Bowl(models.Model, frozen=True, kw_only=True):
        eaters: Mapping[fake_pages.PetKind, int] = {}

    code, text = comparison.run(Bowl=Bowl)
    assert code == 0, text

    plain = fake_pages.changed(Bowl, eaters=(Mapping[str, int], {}))
    text = comparison.mistake(Bowl=plain)
    assert fake_pages.problems(text) == {("eaters", "plain")}


# Objects.


def test_a_schema_without_a_class_does_not_hide_a_loss(comparison) -> None:
    """Skipping a schema is no reason to lose what only it has."""
    tail = {"type": "string"}
    short = {"type": "object", "properties": {"tail": tail}}
    comparison.clones.schemas["ShortPersonResponse"] = short
    pet = comparison.clones.schemas["PetResponse"]["properties"]
    pet["owner"] = {"$ref": "#/components/schemas/ShortPersonResponse"}
    comparison.clones.map("""
        [skipped]
        "api:ShortPersonResponse" = "A person with fewer fields"
        """)

    optional_id = (models.Snowflake | None, None)
    person = fake_pages.changed(fake_pages.Person, id=optional_id)
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(person | None, None),
        friends=(tuple[person, ...], ()),
    )

    text = comparison.mistake(Person=person, Pet=pet)

    assert fake_pages.problems(text) == {("tail", "missing")}
    assert fake_pages.lines(text, "Person (1)")
    assert fake_pages.lines(text, "tail", "[api:ShortPersonResponse]")


def test_the_tag_of_a_skipped_object_is_not_lost(comparison) -> None:
    """The class has no attribute for it, but its JSON has one."""
    comparison.clones.edit(
        "| legs", "| ball | [ball](PET#ball-structure) | a toy |\n| legs"
    )
    comparison.clones.add("""
        ###### Ball Structure

        | Field | Type    | Description    |
        | ----- | ------- | -------------- |
        | type  | integer | `7` for a ball |
        | color | string  | such as red    |
        """)
    comparison.clones.map("""
        [skipped]
        "docs:resources/pet.mdx#Ball Structure" = "To see what is lost"
        """)

    class Ball(models.Model, frozen=True, tag_field="type", tag=7):
        size: int = 0

    pet = fake_pages.changed(fake_pages.Pet, ball=(Ball | None, None))

    text = comparison.mistake(Pet=pet)

    assert fake_pages.problems(text) == {("color", "missing")}


def test_a_large_value_does_not_fill_the_screen(comparison) -> None:
    comparison.clones.edit(
        '"id": "2", "nickname": null',
        '"id": "2", "nickname": null, "diary": ["Dear diary"'
        + ', "x"' * 99
        + "]",
    )

    (line,) = fake_pages.lines(comparison.mistake(), "diary")

    assert "Dear diary" in line
    assert len(line) < 200


def test_the_documentation_also_explains_what_is_deeper(comparison) -> None:
    """The API calls the bits in a person only a string."""
    comparison.clones.edit(
        "| nickname? | ?string | their name |",
        "| nickname? | ?string | their name |\n"
        "| mood | string | [moods](PET#pet-object-moods) |",
    )
    person = comparison.clones.schemas["PersonResponse"]
    person["properties"]["mood"] = {"type": "string"}
    person["required"].append("mood")
    mood = (fake_pages.Mood, fake_pages.Mood(0))
    person = fake_pages.changed(fake_pages.Person, mood=mood)
    pet = fake_pages.changed(
        fake_pages.Pet,
        owner=(person | None, None),
        friends=(tuple[person, ...], ()),
    )

    code, text = comparison.run(Person=person, Pet=pet)

    assert code == 0, text


def test_an_id_may_be_written_as_a_number(comparison) -> None:
    bowl(comparison, "| owner_id | snowflake or integer | whose it is |")

    class Bowl(models.Model, frozen=True, kw_only=True):
        owner_id: models.Snowflake | None = None

    code, text = comparison.run(Bowl=Bowl)
    assert code == 0, text

    plain = fake_pages.changed(Bowl, owner_id=(str | int, ""))
    text = comparison.mistake(Bowl=plain)
    assert fake_pages.problems(text) == {("owner_id", "plain")}


def test_a_table_that_leads_to_objects_is_no_list_of_values(
    comparison,
) -> None:
    comparison.clones.add("""
        ###### Guests

        | Type | Available Component              |
        | ---- | -------------------------------- |
        | 1    | [person](PET#person-object)      |
        """)
    bowl(comparison, "| guests | array of [guests](PET#guests) | who |")

    class Bowl(models.Model, frozen=True, kw_only=True):
        guests: tuple[fake_pages.Person, ...] = ()

    code, text = comparison.run(Bowl=Bowl)
    assert code == 0, text

    wrong = fake_pages.changed(
        Bowl, guests=(tuple[fake_pages.Stranger, ...], ())
    )
    text = comparison.mistake(Bowl=wrong)
    assert fake_pages.problems(text) == {("guests", "wrong class")}


def test_an_error_deep_inside_names_the_way_there(comparison) -> None:
    comparison.clones.map(
        "\n",
        instead_of="""
[classes.Person]
docs = ["resources/pet.mdx#Person Structure"]
api = ["PersonResponse"]
""",
    )
    person = fake_pages.changed(fake_pages.Person, id=bool)

    text = comparison.pet(owner=(person | None, None))

    assert fake_pages.lines(text, "owner", "refused", "at owner.id"), text


def test_an_example_does_not_blame_the_class_in_the_wrong_place(
    comparison,
) -> None:
    """Nobody should add the fields of a friend to a tag."""

    class Tag(models.Model, frozen=True, kw_only=True):
        text: str = ""

    comparison.clones.add("""
        ###### Tag Structure

        | Field | Type   | Description |
        | ----- | ------ | ----------- |
        | text  | string | what it says |
        """)
    comparison.clones.map("""
        [classes.Tag]
        docs = ["resources/pet.mdx#Tag Structure"]
        """)
    pet = fake_pages.changed(fake_pages.Pet, friends=(tuple[Tag, ...], ()))

    text = comparison.mistake(Pet=pet, Tag=Tag)

    assert fake_pages.problems(text) == {("friends", "wrong class")}


def finding(field: str, *causes: str) -> report.Finding:
    """Makes a finding that is an echo of these fields."""
    return report.Finding(
        name="Nest",
        field=field,
        problem=report.Problem.LOST,
        words="",
        source="",
        echo_of=frozenset(("Nest", cause) for cause in causes),
    )


def test_an_echo_disappears_when_its_cause_is_there() -> None:
    cause = finding("size")
    echoes = [finding("inner", "size"), finding("outer", "inner")]
    other = finding("name", "something without a line")

    assert report.without_echoes([*echoes, cause, other]) == [cause, other]


def test_findings_that_explain_each_other_stay() -> None:
    """Otherwise all of them would be gone, and all would look fine."""
    circle = [finding("size", "inner"), finding("inner", "size")]
    itself = finding("again", "again")

    left = report.without_echoes([*circle, itself])

    assert left == [*circle, itself]
