"""Forms that open with something in them."""

from collections.abc import Mapping
from typing import Any, override

import msgspec
import pytest

from interactions import clicks
from phobos import components
from phobos import errors
from phobos import interactions
from phobos import models

Context = interactions.Context
FIELDS: Mapping[str, components.Field[Any]] = {
    "text": components.TextField("Text", max_length=20, required=False),
    "color": components.ChoiceField(
        "Color", choices={"Red": "r", "Blue": "b"}
    ),
    "sure": components.CheckField("Sure?", checked=True),
}


@components.form("edit", "Edit", fields=FIELDS)
async def edit(context: Context, text: str, color: str, *, sure: bool) -> None:
    await context.respond(f"{text!r} {color} {sure}")


class Edit(components.Form[clicks.Target]):
    name = "edit"
    title = "Edit"
    state_type = clicks.Target
    text = components.TextField("Text", max_length=20)

    @override
    async def submit(self, context: Context, state: clicks.Target) -> None:
        await context.respond(f"{state.user_id} {self.text}")


async def open_form(rest, person, form: interactions.FormPayload) -> None:
    """Opens a form with a slash command."""
    context = interactions.InteractionContext(
        clicks.read(person.use("open")), rest
    )
    await context.open_form(form)


async def test_a_person_finds_what_was_there_and_changes_it(
    rest, registry, ada
) -> None:
    registry.add(edit)
    form = edit.build(filled={"text": "Old", "color": "b", "sure": False})

    await open_form(rest, ada, form)
    await registry.handle(clicks.read(ada.fill()))
    untouched = ada.answer["message"]["content"]
    await open_form(rest, ada, form)
    await registry.handle(clicks.read(ada.fill(text="New", sure=True)))
    changed = ada.answer["message"]["content"]

    assert (untouched, changed) == ("'Old' b False", "'New' b True")


async def test_a_class_with_a_state_opens_filled_too(
    rest, registry, ada
) -> None:
    registry.add(Edit())

    await open_form(
        rest, ada, Edit.build(clicks.TARGET, filled={"text": "Old"})
    )
    await registry.handle(clicks.read(ada.fill()))

    assert ada.answer["message"]["content"] == "7 Old"


def test_what_nobody_fills_stays_as_it_was() -> None:
    empty = edit.build()
    form = edit.build(filled={"text": "", "color": ""})
    text, color, sure = form.components
    before = {part.custom_id: part for part in map(inside, empty.components)}

    assert inside(text) == before["text"]
    assert inside(color) == before["color"]
    assert inside(sure) == before["sure"]
    assert inside(sure).default is True


def inside(part: models.Component) -> Any:
    """Returns what stands below a question."""
    assert isinstance(part, models.Label)
    return part.component


def test_a_choice_that_was_picked_from_the_start_can_change() -> None:
    red = models.SelectOption(label="Red", value="r", default=True)
    blue = models.SelectOption(label="Blue", value="b", description="Cold")
    fields = {"color": components.ChoiceField("Color", choices=[red, blue])}

    @components.form("x", "X", fields=fields)
    async def pick(context: Context, color: str) -> None: ...

    picked = [
        [option.default for option in inside(form.components[0]).options]
        for form in (
            pick.build(),
            pick.build(filled={"color": "b"}),
            pick.build(filled={"color": ""}),
        )
    ]
    assert picked == [[True, False], [False, True], [False, False]]
    filled = pick.build(filled={"color": "b"}).components[0]
    assert inside(filled).options[1].description == "Cold"


def test_one_form_does_not_fill_the_next_one() -> None:
    edit.build(filled={"text": "Secret", "color": "r"})

    assert "Secret" not in str(edit.build())
    assert not any(
        one.default for one in inside(edit.build().components[1]).options
    )


@pytest.mark.parametrize(
    ("filled", "expected"),
    [
        ({"txt": "a"}, "The form 'edit' has no field 'txt' to fill."),
        ({"txt": "a"}, "Did you mean text"),
        ({"context": 5}, "has no field 'context' to fill."),
        ({"text": 5}, "with this in 'text'. It takes a text, but got int."),
        ({"text": None}, "It takes a text, but got NoneType."),
        (
            {"text": "a" * 21},
            "The text has 21 characters, but the field takes",
        ),
        ({"color": "Red"}, "This is none of its choices. Use what the bot"),
        ({"color": "green"}, "such as 'r', and not what people read."),
        ({"color": ["r"]}, "one of its choices as a text, but got list."),
        ({"sure": 1}, "It takes True or False, but got int."),
        ({"sure": "yes"}, "It takes True or False, but got str."),
    ],
)
def test_what_does_not_fit_is_loud(filled, expected) -> None:
    with pytest.raises(errors.ComponentError) as caught:
        edit.build(filled=filled)

    assert expected in str(caught.value)


def test_an_error_never_shows_what_was_filled_in() -> None:
    private = "my-private-note-that-is-long"

    for filled in ({"text": private}, {"color": private}, {"sure": private}):
        with pytest.raises(errors.ComponentError) as caught:
            edit.build(filled=filled)
        assert private not in str(caught.value)
        assert caught.value.__cause__ is None


def test_files_cannot_be_filled_in() -> None:
    @components.form("x", "X", fields={"files": components.FileField("Files")})
    async def send(context: Context, files) -> None: ...

    with pytest.raises(errors.ComponentError, match="A FileField always open"):
        send.build(filled={"files": ()})


# Fields that somebody wrote.


class PersonField(components.Field[str], frozen=True):
    """As the guide of 0.0.3 showed it, with nothing but two methods."""

    answer_type = str

    @override
    def draw(self, name: str) -> models.Component:
        return models.UserSelect(custom_id=name)

    @override
    def read(self, part: models.FormPart, found: models.Resolved) -> str:
        return part.values[0]


class FillablePersonField(PersonField, frozen=True):
    """Knows how to start with somebody."""

    @override
    def fill(self, part: models.Component, value: object) -> models.Component:
        if not isinstance(part, models.UserSelect) or not isinstance(
            value, int
        ):
            raise ValueError("It takes the ID of a person.")
        default = models.SelectDefaultValue(
            id=models.Snowflake(value), type=models.SelectDefaultValueType.USER
        )
        return msgspec.structs.replace(part, default_values=(default,))


class LoudField(components.TextField, frozen=True):
    """Changes only how a field of Phobos looks."""

    @override
    def draw(self, name: str) -> models.Component:
        part = super().draw(name)
        assert isinstance(part, models.TextInput)
        return msgspec.structs.replace(part, placeholder="LOUD")


class StrangeField(components.TextField, frozen=True):
    """Draws something that `TextField` cannot fill."""

    @override
    def draw(self, name: str) -> models.Component:
        return models.Checkbox(custom_id=name)


async def test_a_field_with_only_draw_and_read_still_works(
    rest, registry, ada
) -> None:
    fields = {"who": PersonField("Who?"), "why": LoudField("Why?")}

    @components.form("x", "X", fields=fields)
    async def ask(context: Context, who: str, why: str) -> None:
        await context.respond(f"{who} {why}")

    registry.add(ask)
    form = ask.build(filled={"why": "Because"})
    assert inside(form.components[1]).placeholder == "LOUD"
    await open_form(rest, ada, form)
    await registry.handle(
        clicks.read(ada.fill(who={"id": "70", "username": "eve"}))
    )

    assert ada.answer["message"]["content"] == "70 Because"
    with pytest.raises(errors.ComponentError, match="A PersonField always"):
        ask.build(filled={"who": 70})


def test_a_field_can_learn_to_be_filled() -> None:
    fields = {"who": FillablePersonField("Who?"), "odd": StrangeField("Odd?")}

    @components.form("x", "X", fields=fields)
    async def ask(context: Context, who: str, odd: str) -> None: ...

    (default,) = inside(
        ask.build(filled={"who": 70}).components[0]
    ).default_values
    assert default.id == 70
    with pytest.raises(errors.ComponentError, match="It takes the ID of"):
        ask.build(filled={"who": "eve"})
    with pytest.raises(errors.ComponentError, match="A StrangeField always"):
        ask.build(filled={"odd": "x"})


@pytest.mark.parametrize(
    "wrong",
    [
        [components.TextField("Why?")],
        {"why": "Why?"},
        {"why": components.TextField},
        5,
        None,
    ],
)
def test_fields_that_are_no_dict_say_what_to_write(wrong) -> None:
    with pytest.raises(errors.PhobosError, match="fields must be a dict"):
        components.form("x", "X", fields=wrong)


async def test_the_longest_text_still_opens(rest, registry, ada) -> None:
    fields = {"why": components.TextField("Why?")}

    @components.form("x", "X", fields=fields)
    async def ask(context: Context, why: str) -> None:
        await context.respond(f"{len(why)}")

    registry.add(ask)
    await open_form(rest, ada, ask.build(filled={"why": "a" * 4000}))
    await registry.handle(clicks.read(ada.fill()))
    assert ada.answer["message"]["content"] == "4000"
    with pytest.raises(errors.ComponentError, match="up to 4000"):
        ask.build(filled={"why": "a" * 4001})
