"""People open a form, fill it in and send it."""

import asyncio
from collections.abc import AsyncIterator, Sequence
import json
from typing import override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful
from phobos import shared
from phobos.interactions import contexts

PRIVATE = 1 << 6


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        server.commands = [{"type": 1, "name": "report", "description": "x"}]
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
def registry(rest) -> components.ComponentRegistry:
    return components.ComponentRegistry(rest)


@pytest.fixture
def ada(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord)


def read(raw: dict) -> events.InteractionCreate:
    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    assert isinstance(event, events.InteractionCreate)
    return event


def shown(discord) -> list[tuple[str, bool]]:
    """Returns every later message, and whether it is private."""
    return [
        (one["content"], bool(one["flags"] & PRIVATE))
        for one in discord.channels[0]
    ]


def first(person) -> tuple[str, bool]:
    """Returns the first answer, and whether it is private."""
    message = person.answer["message"]
    return message["content"], bool(message["flags"] & PRIVATE)


class Target(models.Model, frozen=True, kw_only=True):
    """The person a report is about."""

    user_id: models.Snowflake


TARGET = Target(user_id=models.Snowflake(7))


class Explain(components.Button[Target]):
    name = "report-explain"
    label = "Explain"
    state_type = Target

    @override
    async def click(
        self, context: interactions.Context, state: Target
    ) -> None:
        await context.open_form(Reason.build(state))


class Reason(components.Form[Target]):
    name = "report-reason"
    title = "Report a member"
    state_type = Target
    reason = components.TextField("What happened?", long=True)

    @override
    async def submit(
        self, context: interactions.Context, state: Target
    ) -> None:
        await context.respond(f"<@{state.user_id}> reported: {self.reason}")


@commands.command("report", "Report someone")
async def report(context: interactions.Context) -> None:
    await context.open_form(Reason.build(TARGET))


async def open_form(rest, person, form: interactions.FormPayload) -> None:
    """Opens a form with a slash command."""
    context = interactions.InteractionContext(read(person.use("report")), rest)
    await context.open_form(form)


async def post(discord, rest, part: models.Component) -> dict:
    row = layouts.row(part)
    await rest.send(5, layouts.Message(content="Hi", components=[row]))
    return discord.channels[5][-1]


# Opening.


async def test_a_form_opens_from_a_button(
    discord, rest, registry, ada
) -> None:
    registry.add(Explain())
    registry.add(Reason())
    message = await post(discord, rest, Explain.build(TARGET))

    await registry.handle(read(ada.press("Explain", message)))
    form = ada.answer["data"]
    await registry.handle(read(ada.fill(reason="Spam")))

    assert form["title"] == "Report a member"
    (label,) = form["components"]
    assert label["label"] == "What happened?"
    assert label["component"]["style"] == 2  # Several lines.
    assert shown(discord) == [("<@7> reported: Spam", False)]


async def test_a_form_opens_from_a_menu(discord, rest, registry, ada) -> None:
    class Why(components.Menu[Target]):
        name = "why"
        choices = ("Spam", "Other")
        state_type = Target

        @override
        async def pick(
            self,
            context: interactions.Context,
            state: Target,
            values: Sequence[str],
        ) -> None:
            await context.open_form(Reason.build(state))

    registry.add(Why())
    registry.add(Reason())
    message = await post(discord, rest, Why.build(TARGET))
    await registry.handle(read(ada.pick(message, "Other")))
    await registry.handle(read(ada.fill(reason="Rude")))

    assert shown(discord) == [("<@7> reported: Rude", False)]


async def test_a_form_opens_from_a_slash_command(
    discord, rest, registry, ada, caplog
) -> None:
    slash = commands.CommandRegistry(rest)
    slash.add(report)
    registry.add(Reason())

    await slash.handle(read(ada.use("report")))
    assert ada.answer["type"] == 9
    await registry.handle(read(ada.fill(reason="Spam")))

    assert first(ada) == ("<@7> reported: Spam", False)
    assert shown(discord) == []
    assert caplog.records == []  # Nobody misses an answer.


async def test_in_chat_a_form_explains_what_to_do_instead(
    discord, rest, ada, caplog
) -> None:
    registry = commands.CommandRegistry(rest)
    registry.add(report)
    raw = json.dumps(ada.write("!report")).encode()
    event = events.decode("MESSAGE_CREATE", raw)
    assert isinstance(event, events.MessageCreate)

    found = registry.find(["report"])
    await registry.run(found, chat.ChatContext(event, rest), {})

    answer = discord.channels[5][-1]
    assert answer["content"] == (
        "A chat message cannot open a form, so please use the slash command "
        "instead."
    )
    assert "phobos" not in caplog.text


async def test_a_form_works_in_a_new_bot(discord, rest, ada) -> None:
    await open_form(rest, ada, Reason.build(TARGET))

    other_bot = components.ComponentRegistry(rest)
    other_bot.add(Reason())
    await other_bot.handle(read(ada.fill(reason="Spam")))

    assert first(ada) == ("<@7> reported: Spam", False)


async def test_a_form_can_change_the_message_with_its_button(
    discord, rest, registry, ada
) -> None:
    class Rename(Reason):
        name = "rename"

        @override
        async def submit(
            self, context: interactions.Context, state: Target
        ) -> None:
            await context.update(self.reason)

    message = await post(discord, rest, Explain.build(TARGET))
    context = interactions.InteractionContext(
        read(ada.press("Explain", message)), rest
    )
    await context.open_form(Rename.build(TARGET))
    registry.add(Rename())
    await registry.handle(read(ada.fill(reason="New")))

    assert ada.answer["type"] == 7
    assert ada.answer["message"]["content"] == "New"
    assert ada.answer["message"]["id"] == message["id"]


# When it cannot open.


async def test_a_form_cannot_open_another_form(
    discord, rest, registry, ada, caplog
) -> None:
    class Again(Reason):
        name = "again"

        @override
        async def submit(
            self, context: interactions.Context, state: Target
        ) -> None:
            await context.open_form(Reason.build(state))

    registry.add(Again())
    await open_form(rest, ada, Again.build(TARGET))
    await registry.handle(read(ada.fill(reason="x")))

    assert first(ada) == ("Something went wrong.", True)
    assert "cannot open a form from another form. Answer with a" in caplog.text


async def test_a_form_after_an_answer_says_that_it_must_come_first(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("report")), rest)
    await context.respond("Wait")

    with pytest.raises(errors.ComponentError, match="must be the first"):
        await context.open_form(Reason.build(TARGET))

    await context.respond("Still here")
    assert first(ada) == ("Wait", False)
    assert shown(discord) == [("Still here", False)]


async def test_a_form_after_slow_work_tells_the_author_why(
    discord, rest, ada, monkeypatch, caplog
) -> None:
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)

    @commands.command("report", "Report someone")
    async def slow(context: interactions.Context) -> None:
        async with asyncio.timeout(5):
            while ada.tokens[-1] not in discord.answers:
                await asyncio.sleep(0.001)
        await context.open_form(Reason.build(TARGET))

    registry = commands.CommandRegistry(rest)
    registry.add(slow)
    await registry.handle(read(ada.use("report")))

    assert ada.answer["type"] == 5
    assert "it took more than two seconds" in caplog.text
    assert "Open the form first." in caplog.text
    # "Thinking" was public, and errors are private. So it goes away.
    assert shown(discord) == [("Something went wrong.", True)]


async def test_an_error_after_the_form_opened_is_private(
    discord, rest, ada
) -> None:
    @commands.command("report", "Report someone")
    async def broken(context: interactions.Context) -> None:
        await context.open_form(Reason.build(TARGET))
        raise errors.CheckFailedError("Too late.")

    registry = commands.CommandRegistry(rest)
    registry.add(broken)
    await registry.handle(read(ada.use("report")))

    assert ada.answer["type"] == 9
    assert shown(discord) == [("Too late.", True)]


async def test_a_form_that_discord_refuses_leaves_room_for_an_answer(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("report")), rest)
    form = interactions.FormPayload(custom_id="x", title="", components=())

    with pytest.raises(errors.HTTPError):
        await context.open_form(form)
    assert not context.is_answered
    await context.respond("Sorry")

    assert first(ada) == ("Sorry", False)


# Fields.


class Survey(components.Form[components.Empty]):
    name = "survey"
    title = "Survey"
    state_type = components.Empty
    text = components.TextField(
        "Name", description="Any name", required=False, max_length=5
    )
    color = components.ChoiceField("Colour", choices={"Red": "r", "Blue": "b"})
    pet = components.ChoiceField("Pet", choices=["Cat"], required=False)
    agree = components.CheckField("Agree?")
    files = components.FileField("Pictures", required=False, max_files=2)

    def __init__(self) -> None:
        self.got: list[tuple] = []

    @override
    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        names = [file.filename for file in self.files]
        self.got.append((self.text, self.color, self.pet, self.agree, names))
        await context.respond("Thanks")


async def test_every_setting_of_a_field_reaches_discord(rest, ada) -> None:
    class Order(components.Form[components.Empty]):
        name = "order"
        title = "Your order"
        state_type = components.Empty
        note = components.TextField(
            "Note",
            "For the cook",
            long=True,
            required=False,
            placeholder="No onions",
            min_length=2,
            max_length=30,
        )
        size = components.ChoiceField("Size", choices={"Big": "b"})
        extra = components.ChoiceField(
            "Extra", choices=["Cheese"], required=False
        )
        gift = components.CheckField("A gift?", checked=True)
        proof = components.FileField(
            "Proof",
            required=False,
            max_files=3,
            file_types=["image", ".pdf"],
        )

        @override
        async def submit(self, context, state) -> None: ...

    await open_form(rest, ada, Order.build(components.Empty()))

    def label(text: str, component: dict, **more: str) -> dict:
        return {"type": 18, "label": text, "component": component} | more

    big = {"label": "Big", "value": "b"}
    cheese = {"label": "Cheese", "value": "Cheese"}
    assert ada.answer["data"] == {
        "custom_id": "order~",
        "title": "Your order",
        "components": [
            label(
                "Note",
                {
                    "type": 4,
                    "custom_id": "note",
                    "style": 2,
                    "min_length": 2,
                    "max_length": 30,
                    "required": False,
                    "placeholder": "No onions",
                },
                description="For the cook",
            ),
            label("Size", {"type": 3, "custom_id": "size", "options": [big]}),
            label(
                "Extra",
                {
                    "type": 3,
                    "custom_id": "extra",
                    "options": [cheese],
                    "min_values": 0,
                    "required": False,
                },
            ),
            label(
                "A gift?", {"type": 23, "custom_id": "gift", "default": True}
            ),
            label(
                "Proof",
                {
                    "type": 19,
                    "custom_id": "proof",
                    "min_values": 0,
                    "max_values": 3,
                    "required": False,
                    "file_types": ["image", ".pdf"],
                },
            ),
        ],
    }


async def send(rest, ada, form: components.Form, change=None, **values):
    """Opens a form, fills it in, and hands it to a bot."""
    registry = components.ComponentRegistry(rest)
    registry.add(form)
    await open_form(rest, ada, form.build(components.Empty()))
    raw = ada.fill(**values)
    if change is not None:
        change(raw["data"])
    await registry.handle(read(raw))


async def test_every_kind_of_field_arrives_with_its_type(rest, ada) -> None:
    survey = Survey()

    def mix(data: dict) -> None:
        # Discord promises no order, only `values` has the right one.
        files = data["resolved"]["attachments"]
        data["resolved"]["attachments"] = dict(reversed(files.items()))

    await send(
        rest,
        ada,
        survey,
        mix,
        text="Eve",
        color="Blue",
        pet="Cat",
        agree=True,
        files=["a.png", "b.png"],
    )
    await send(rest, ada, survey, color="Red")

    assert survey.got == [
        ("Eve", "b", "Cat", True, ["a.png", "b.png"]),
        ("", "r", "", False, []),
    ]


async def test_what_discord_leaves_out_is_an_empty_answer(rest, ada) -> None:
    survey = Survey()

    def thin(data: dict) -> None:
        data["components"] = [
            part
            for part in data["components"]
            if part["component"]["custom_id"] == "color"
        ]

    await send(rest, ada, survey, thin, color="Red")

    assert survey.got == [("", "r", "", False, [])]


def change(name: str, **new):
    """Returns a change that no app of Discord would let through."""

    def do(data: dict) -> None:
        for part in data["components"]:
            if part["component"]["custom_id"] == name:
                part["component"].update(new)

    return do


@pytest.mark.parametrize(
    ("trick", "text"),
    [
        (change("text", value="x" * 6), '"Name" needs 0 to 5 characters.'),
        (change("color", values=["g"]), '"Colour" needs one of'),
        (change("color", values=[]), '"Colour" needs one of'),
        (change("color", values=["r", "b"]), '"Colour" needs one of'),
        (change("pet", values=["Dog"]), '"Pet" needs one of'),
        (change("files", values=["1"]), '"Pictures" lost a file.'),
        (change("color", custom_id="x"), '"Colour" needs one of'),
    ],
)
async def test_what_breaks_a_rule_never_reaches_the_code(
    rest, ada, trick, text
) -> None:
    survey = Survey()

    await send(rest, ada, survey, trick, color="Red")

    answer, is_private = first(ada)
    assert answer.startswith(text)
    assert is_private
    assert survey.got == []


@pytest.mark.parametrize("value", ["", None, 5])
async def test_a_required_answer_cannot_be_left_out(rest, ada, value) -> None:
    class Ask(components.Form[components.Empty]):
        name = "ask"
        title = "Ask"
        state_type = components.Empty
        why = components.TextField("Why?")
        proof = components.FileField("Proof")

        @override
        async def submit(self, context, state) -> None:
            raise AssertionError("It is empty")

    filled = {"why": "x", "proof": ["a.png"]}
    await send(rest, ada, Ask(), change("why", value=value), **filled)
    assert first(ada) == ('"Why?" needs an answer.', True)
    await send(rest, ada, Ask(), change("proof", values=[]), **filled)
    assert first(ada) == ('"Proof" needs a file.', True)


async def test_too_many_files_are_refused(rest, ada) -> None:
    survey = Survey()

    def many(data: dict) -> None:
        files = {str(n): {"id": str(n), "filename": "a"} for n in range(1, 4)}
        data["resolved"] = {"attachments": files}
        change("files", values=list(files))(data)

    await send(rest, ada, survey, many, color="Red")

    assert first(ada) == ('"Pictures" takes up to 2 files.', True)


# Functions.


async def test_a_function_can_be_a_form(discord, rest, ada) -> None:
    values = shared.Values()
    values.put(int, 5)
    got = []

    @components.form(
        "ask",
        "Ask",
        Target,
        fields={
            "why": components.TextField("Why?"),
            "sure": components.CheckField("Sure?"),
            "files": components.FileField("Files", required=False),
        },
    )
    async def ask(
        context: interactions.Context,
        state: Target,
        *,
        why: str,
        number: shared.Shared[int],
        sure: bool,
        files: Sequence[models.Attachment],
    ) -> None:
        got.append((state, why, number, sure, files))
        await context.respond("Thanks", private=True)

    registry = components.ComponentRegistry(rest, shared=values)
    registry.add(ask)
    await open_form(rest, ada, ask.build(TARGET))
    await registry.handle(read(ada.fill(why="So", sure=True)))

    assert first(ada) == ("Thanks", True)
    assert got == [(TARGET, "So", 5, True, [])]


async def test_two_people_can_send_one_form_at_the_same_time(
    discord, rest, registry, ada
) -> None:
    both = asyncio.Barrier(2)
    bob = fake_discord.FakePerson(discord, name="bob")

    class Slow(Reason):
        name = "slow"

        @override
        async def submit(self, context, state) -> None:
            await both.wait()
            await context.respond(f"{context.user.username}: {self.reason}")

    form = Slow()
    registry.add(form)
    for person in (ada, bob):
        await open_form(rest, person, Slow.build(TARGET))
    async with asyncio.timeout(5):
        await asyncio.gather(
            registry.handle(read(ada.fill(reason="one"))),
            registry.handle(read(bob.fill(reason="two"))),
        )

    assert first(ada) == ("ada: one", False)
    assert first(bob) == ("bob: two", False)
    with pytest.raises(errors.NoValueError, match="Slow has no answer to"):
        _ = form.reason


def test_a_form_that_extends_another_one_has_its_fields_too() -> None:
    class More(Reason):
        name = "more"
        proof = components.FileField("Proof", required=False)

    class Less(More):
        reason = None

    assert list(More.fields) == ["reason", "proof"]
    assert list(Less.fields) == ["proof"]
    assert list(Reason.fields) == ["reason"]


@pytest.mark.parametrize(
    "kind", [list[models.Attachment], Sequence[models.Attachment]]
)
def test_files_can_have_both_types_for_a_list(kind) -> None:
    fields = {"files": components.FileField("Files")}

    @components.form("x", "X", fields=fields)
    async def ask(context: interactions.Context, files: kind) -> None: ...

    async def wrong(
        context: interactions.Context, files: list[models.User]
    ) -> None: ...

    async def wrong_too(
        context: interactions.Context, files: Sequence[models.User]
    ) -> None: ...

    async def one(
        context: interactions.Context, files: models.Attachment
    ) -> None: ...

    assert ask.name == "x"
    for function in (wrong, wrong_too, one):
        with pytest.raises(errors.SignatureError, match="'files' gets list"):
            components.form("x", "X", fields=fields)(function)
