"""The comparison with Discord notices mistakes in lists of values."""

import enum
from typing import Literal

from comparison import fake_pages
from phobos import models


def test_a_value_that_is_missing_is_reported(comparison) -> None:
    class PetKind(models.OpenEnum):
        CAT = 1

    text = comparison.mistake(PetKind=PetKind)

    assert fake_pages.lines(text, "DOG", "missing", "2")


def test_a_value_that_discord_does_not_list_is_reported(comparison) -> None:
    class PetKind(models.OpenEnum):
        CAT = 1
        DOG = 2
        BIRD = 3

    assert fake_pages.lines(
        comparison.mistake(PetKind=PetKind), "BIRD", "invented"
    )


def test_a_wrong_number_and_a_wrong_name_are_reported(comparison) -> None:
    class Mood(enum.IntFlag):
        HAPPY = 1 << 0
        SLEEPY = 1 << 2

    class PetKind(models.OpenEnum):
        DOG = 1
        CAT = 2

    text = comparison.mistake(Mood=Mood, PetKind=PetKind)

    assert fake_pages.lines(text, "SLEEPY", "missing", "2")
    assert fake_pages.lines(text, "SLEEPY", "invented", "4")
    assert fake_pages.lines(text, "DOG", "wrong name", "CAT")


def test_a_list_of_texts_needs_an_enum_that_stays_open(comparison) -> None:
    comparison.clones.add("""
        ###### Pet Sizes

        | Type    | Description |
        |---------|-------------|
        | `tiny`  | a mouse     |
        | `x-big` | a horse     |
        """)
    comparison.clones.map("""
        [classes.Size]
        docs = ["resources/pet.mdx#Pet Sizes"]
        """)

    class Closed(enum.StrEnum):
        TINY = "tiny"
        X_BIG = "x-big"

    class Open(enum.StrEnum):
        TINY = "tiny"
        X_BIG = "x-big"

        @classmethod
        def _missing_(cls, value: object) -> "Open":
            member = str.__new__(cls, value)
            member._value_ = value
            return member

    code, text = comparison.run(Size=Open)
    assert code == 0, text
    text = comparison.mistake(Size=Closed)
    assert fake_pages.lines(text, "new value", "refused")


def test_a_text_from_tomorrow_must_load(comparison) -> None:
    comparison.clones.add("""
        ###### Pet Sizes

        | Type  | Description |
        |-------|-------------|
        | small | a mouse     |
        | big   | a horse     |

        ###### Box Structure

        | Field | Type   | Description                    |
        |-------|--------|--------------------------------|
        | size  | string | one of the [sizes](PET#pet-sizes) |
        """)
    comparison.clones.map("""
        [classes.Box]
        docs = ["resources/pet.mdx#Box Structure"]

        [skipped]
        "docs:resources/pet.mdx#Pet Sizes" = "Only two sizes"
        """)

    class Box(models.Model, frozen=True, kw_only=True):
        size: Literal["small", "big"] = "big"

    text = comparison.mistake(Box=Box)

    assert fake_pages.problems(text) == {("size", "refused")}


def test_a_new_value_may_not_become_a_known_one(comparison) -> None:
    class PetKind(models.OpenEnum):
        CAT = 1
        DOG = 2

        @classmethod
        def _missing_(cls, value: object) -> "PetKind":
            return cls.CAT

    class Mood(enum.IntFlag, boundary=enum.CONFORM):
        HAPPY = 1 << 0
        SLEEPY = 1 << 1

    pet = fake_pages.changed(
        fake_pages.Pet, kind=(PetKind, PetKind.CAT), mood=(Mood, Mood(0))
    )
    text = comparison.mistake(PetKind=PetKind, Mood=Mood, Pet=pet)

    assert fake_pages.problems(text) == {
        ("kind", "lost"),
        ("mood", "lost"),
        ("(a new value)", "refused"),
    }


def test_bits_need_a_flag_class(comparison) -> None:
    class Mood(models.OpenEnum):
        HAPPY = 1 << 0
        SLEEPY = 1 << 1

    assert fake_pages.lines(comparison.mistake(Mood=Mood), "IntFlag")


def test_numbers_that_are_no_bits_need_an_enum(comparison) -> None:
    comparison.clones.edit("| DOG | 2 | barks |", "| DOG | 3 | barks |")
    comparison.clones.schemas["PetKinds"]["oneOf"][1]["const"] = 3

    class PetKind(enum.IntFlag):
        CAT = 1
        DOG = 3

    assert fake_pages.lines(comparison.mistake(PetKind=PetKind), "OpenEnum")


def test_an_enum_must_accept_a_number_from_tomorrow(comparison) -> None:
    class PetKind(enum.IntEnum):
        CAT = 1
        DOG = 2

    text = comparison.mistake(PetKind=PetKind)

    assert fake_pages.lines(text, "new value", "refused")
