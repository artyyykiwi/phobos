"""The first guesses of people get an error that says what to write."""

import json
from typing import Any, override

import pytest

from interactions import clicks
from phobos import chat
from phobos import components
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import testing

Context = interactions.Context


@components.button("yes", "Yes")
async def agree(context: Context) -> None: ...


@components.menu("color", choices=["Red"])
async def pick_color(context: Context, picked: list[str]) -> None: ...


@components.form("note", "Note", fields={"text": components.TextField("Text")})
async def write_note(context: Context, text: str) -> None: ...


class Agree(components.Button[components.Empty]):
    name = "agree"
    label = "Yes"

    @override
    async def click(self, context: Context, state: components.Empty) -> None:
        """Nobody clicks it here."""


class Note(components.Form[components.Empty]):
    name = "note-class"
    title = "Note"
    text = components.TextField("Text")

    @override
    async def submit(self, context: Context, state: components.Empty) -> None:
        """Nobody sends it here."""


def problems(message: layouts.Message) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    return caught.value.problems


# A button, a menu or a form that is not built.


@pytest.mark.parametrize(
    ("part", "problem"),
    [
        (
            agree,
            " has the button 'agree' itself. Write agree.build(...) to make "
            "one for this message",
        ),
        (
            pick_color,
            " has the menu 'pick_color' itself. Write pick_color.build(...) "
            "to make one for this message",
        ),
        (
            Agree(),
            " has the button 'Agree' itself. Write Agree.build(...) to make "
            "one for this message",
        ),
        (
            Agree,
            " has the button 'Agree' itself. Write Agree.build(...) to make "
            "one for this message",
        ),
        (
            write_note,
            " cannot hold the form 'write_note'. Open it with "
            "context.open_form(write_note.build(...))",
        ),
        (
            Note,
            " cannot hold the form 'Note'. Open it with "
            "context.open_form(Note.build(...))",
        ),
    ],
)
def test_a_part_that_is_not_built_is_called_by_its_name(part, problem) -> None:
    for place, message in {
        "components": layouts.Message("x", components=[part]),
        "layouts.row": layouts.Message("x", components=[layouts.row(part)]),
        "layouts.layout": layouts.layout("x", part),
        "layouts.section(beside=...)": layouts.layout(
            layouts.section("x", beside=part)
        ),
    }.items():
        assert problems(message) == (f"{place}{problem}",)


def read(event: str, raw: dict) -> Any:
    return events.decode(event, json.dumps(raw).encode())


@pytest.fixture(params=["command", "test"])
def context(request, rest, ada) -> Context:
    """Returns the context of a real command, and the one of a test."""
    if request.param == "test":
        return testing.FakeContext()
    return interactions.InteractionContext(clicks.read(ada.use("open")), rest)


@pytest.mark.parametrize(
    ("form", "problem"),
    [
        (
            write_note,
            "This is the form 'write_note' itself. Write "
            "context.open_form(write_note.build(...)).",
        ),
        (
            Note(),
            "This is the form 'Note' itself. Write "
            "context.open_form(Note.build(...)).",
        ),
        (
            Note,
            "This is the form 'Note' itself. Write "
            "context.open_form(Note.build(...)).",
        ),
        (
            agree,
            "context.open_form takes what `build` of a form returns, and "
            "this is the button 'agree'.",
        ),
        (
            "private",
            "context.open_form takes what `build` of a form returns, and "
            "this is str.",
        ),
    ],
)
async def test_only_a_form_that_is_built_can_open(
    discord, context, form, problem
) -> None:
    with pytest.raises(errors.ComponentError) as caught:
        await context.open_form(form)

    assert str(caught.value) == problem
    assert not context.is_answered
    assert discord.calls == []
    # Nothing has happened, so the right form still opens.
    await context.open_form(write_note.build())
    assert context.is_answered


async def test_the_fields_of_discord_still_open_a_form(
    rest, ada, context
) -> None:
    raw: Any = json.loads(models.encode(write_note.build()))

    await context.open_form(raw)

    assert context.is_answered


# `context.send` of other libraries.


def make_chat_context(rest, person) -> chat.ChatContext:
    said = read("MESSAGE_CREATE", person.write("!roll"))
    return chat.ChatContext(said, rest)


@pytest.mark.parametrize("kind", ["command", "chat", "test"])
async def test_send_leads_to_respond(discord, rest, ada, kind) -> None:
    context: Any = testing.FakeContext()
    if kind == "command":
        event = clicks.read(ada.use("open"))
        context = interactions.InteractionContext(event, rest)
    elif kind == "chat":
        context = make_chat_context(rest, ada)

    whole = layouts.Message("Hi")
    for wrong in (
        lambda: context.send("Hi"),
        lambda: context.send("Hi", private=True),
        lambda: context.send(whole),
    ):
        with pytest.raises(errors.CommandError) as caught:
            await wrong()
        assert str(caught.value) == (
            "context.send is for Phobos itself. Write await "
            'context.respond("Hi").'
        )
    assert discord.calls == []

    answer = await context.send(whole, private=False)
    assert isinstance(answer, interactions.Answer)
