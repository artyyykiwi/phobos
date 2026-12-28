"""People click, pick and turn pages, also after a restart."""

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
import json
import os
import pathlib
import subprocess
import sys
from typing import override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful
from phobos import shared
from phobos.interactions import contexts

PRIVATE = 1 << 6
ROOT = pathlib.Path(__file__).parents[2]


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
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


@pytest.fixture
def bob(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord, name="bob")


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


async def post(discord, rest, *parts: models.Component) -> dict:
    """Sends a message with one row for each part."""
    rows = [layouts.row(part) for part in parts]
    await rest.send(5, layouts.Message(content="Hi", components=rows))
    return discord.channels[5][-1]


class Target(models.Model, frozen=True, kw_only=True):
    """The person a report is about."""

    user_id: models.Snowflake


class Explain(components.Button[Target]):
    name = "report-explain"
    label = "Explain"
    style = components.ButtonStyle.DANGER
    state_type = Target

    @override
    async def click(
        self, context: interactions.Context, state: Target
    ) -> None:
        await context.respond(f"About <@{state.user_id}>")


TARGET = Target(user_id=models.Snowflake(7))


# Buttons.


async def test_a_button_brings_back_its_data(
    discord, rest, registry, ada
) -> None:
    registry.add(Explain())
    button = Explain.build(Target(user_id=models.Snowflake(2**63 + 5)))

    message = await post(discord, rest, button)
    await registry.handle(read(ada.press("Explain", message)))

    (row,) = message["components"]
    (sent,) = row["components"]
    assert (sent["label"], sent["style"]) == ("Explain", 4)
    assert shown(discord) == [(f"About <@{2**63 + 5}>", False)]


async def test_a_function_can_be_a_button(
    discord, rest, registry, ada
) -> None:
    @components.button("again", "Roll again", components.Empty)
    async def again(
        context: interactions.Context, state: components.Empty
    ) -> None:
        assert state == components.Empty()
        await context.respond("Rolled")

    registry.add(again)

    message = await post(
        discord, rest, again.build(components.Empty()), Explain.build(TARGET)
    )
    await registry.handle(read(ada.press("Roll again", message)))

    assert shown(discord) == [("Rolled", False)]


NEW_PROCESS = """
import asyncio, json, sys
from phobos import components, events, restful
from interactions import test_components

async def main(url, token):
    async with restful.RESTClient(token, url=url) as rest:
        registry = components.ComponentRegistry(rest)
        registry.add(test_components.Explain())
        registry.add(test_components.Book())
        registry.add(test_components.Color())
        for line in sys.stdin:
            event = events.decode("INTERACTION_CREATE", line.encode())
            await registry.handle(event)

asyncio.run(main(*sys.argv[1:]))
"""


async def click_in_a_new_process(discord, *raw: dict) -> None:
    """Handles clicks in a process that knows nothing of this one."""
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        NEW_PROCESS,
        discord.url,
        fake_rest.TOKEN,
        cwd=ROOT,
        env=os.environ
        | {"PYTHONPATH": os.pathsep.join(("src", ".", "tests"))},
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    lines = "".join(json.dumps(one) + "\n" for one in raw)
    _, complaints = await process.communicate(lines.encode())
    assert (process.returncode, complaints.decode()) == (0, "")


async def test_a_button_works_in_a_new_process_with_its_data(
    discord, rest, ada
) -> None:
    message = await post(discord, rest, Explain.build(TARGET))

    await click_in_a_new_process(discord, ada.press("Explain", message))

    assert shown(discord) == [("About <@7>", False)]


# Whoever clicks sees what went wrong, and nobody else does.


async def refuse(context: interactions.Context) -> None:
    raise errors.CheckFailedError("This is not your note.")


async def fail(context: interactions.Context) -> None:
    raise RuntimeError("secret")


@pytest.mark.parametrize(
    "trouble",
    [
        (refuse, "This is not your note."),
        (fail, "Something went wrong."),
    ],
)
@pytest.mark.parametrize("place", ["check", "work", "registry", "plugin"])
async def test_an_error_or_a_refusal_is_seen_only_by_who_clicked(
    discord, rest, ada, trouble, place
) -> None:
    trouble, text = trouble

    @components.button(
        "x", "Go", Target, checks=[trouble] if place == "check" else []
    )
    async def go(context: interactions.Context, state: Target) -> None:
        if place == "work":
            await trouble(context)
        raise AssertionError("It ran without permission")

    registry = components.ComponentRegistry(
        rest, checks=[trouble] if place == "registry" else []
    )
    registry.add(go, checks=[trouble] if place == "plugin" else [])

    message = await post(discord, rest, go.build(TARGET))
    before = dict(message)
    await registry.handle(read(ada.press("Go", message)))

    assert shown(discord) == [(text, True)]
    assert ada.answer["type"] == 6  # People see nothing of this one.
    assert discord.channels[5] == [before]


async def test_a_refusal_after_a_public_answer_stays_private(
    discord, rest, registry, ada
) -> None:
    @components.button("x", "Go", Target)
    async def go(context: interactions.Context, state: Target) -> None:
        await context.respond("For everybody")
        await refuse(context)

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert shown(discord) == [
        ("For everybody", False),
        ("This is not your note.", True),
    ]


async def test_an_ephemeral_button_answers_in_private(
    discord, rest, registry, ada
) -> None:
    @components.button("x", "Go", Target, ephemeral=True)
    async def go(context: interactions.Context, state: Target) -> None:
        await context.respond("For you")

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert shown(discord) == [("For you", True)]


async def test_a_click_may_end_in_silence(
    discord, rest, registry, ada, caplog
) -> None:
    @components.button("x", "Go", Target)
    async def go(context: interactions.Context, state: Target) -> None: ...

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert ada.answer["type"] == 6
    assert shown(discord) == []
    assert caplog.records == []


async def test_a_slow_click_can_still_change_the_message(
    discord, rest, registry, ada, monkeypatch
) -> None:
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)

    @components.button("x", "Go", Target)
    async def go(context: interactions.Context, state: Target) -> None:
        async with asyncio.timeout(5):
            while ada.tokens[-1] not in discord.answers:
                await asyncio.sleep(0.001)
        await context.update("Done")

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert ada.answer["type"] == 6
    assert ada.answer["message"]["content"] == "Done"
    assert shown(discord) == []


async def test_a_click_on_a_message_that_is_gone_tells_the_person(
    discord, rest, registry, ada, caplog
) -> None:
    @components.button("x", "Go", Target)
    async def go(context: interactions.Context, state: Target) -> None:
        gone = fake_rest.RefusedError(404, 10008, "Unknown Message")
        discord.accidents.append(fake_rest.Accident(refused=gone))
        await context.update("Changed")

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert shown(discord) == [("Something went wrong.", True)]
    assert "The button 'x' failed" in caplog.text


# The registry.


async def test_hooks_and_checks_run_from_the_outside_to_the_inside(
    discord, rest, ada
) -> None:
    order: list[str] = []

    def note(name: str) -> tuple[hooks.Check, hooks.Hook]:
        async def check(context: interactions.Context) -> None:
            order.append(f"{name} check")

        @hooks.hook
        async def around(context: interactions.Context) -> AsyncIterator[None]:
            order.append(f"{name} starts")
            yield
            order.append(f"{name} ends")

        return check, around

    bot, plugin, own = note("bot"), note("plugin"), note("own")

    @components.button("x", "Go", Target, checks=[own[0]], hooks=[own[1]])
    async def go(context: interactions.Context, state: Target) -> None:
        order.append("work")

    registry = components.ComponentRegistry(
        rest, checks=[bot[0]], hooks=[bot[1]]
    )
    registry.add(go, checks=[plugin[0]], hooks=[plugin[1]])
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))

    assert order == [
        *("bot starts", "plugin starts", "own starts"),
        *("bot check", "plugin check", "own check", "work"),
        *("own ends", "plugin ends", "bot ends"),
    ]


async def test_a_cooldown_works_on_a_button(
    discord, rest, registry, ada
) -> None:
    @components.button(
        "x", "Go", Target, checks=[hooks.Cooldown(1, seconds=60)]
    )
    async def go(context: interactions.Context, state: Target) -> None:
        await context.respond("Yes")

    registry.add(go)
    message = await post(discord, rest, go.build(TARGET))
    for _ in range(2):
        await registry.handle(read(ada.press("Go", message)))

    (first, second) = shown(discord)
    assert first == ("Yes", False)
    assert second[1]
    assert "again" in second[0]


async def test_a_plugin_can_be_off_in_one_server(
    discord, rest, registry
) -> None:
    registry.add(Explain(), is_enabled=lambda server: server != 20)
    message = await post(discord, rest, Explain.build(TARGET))

    for server in (20, 21, None):
        person = fake_discord.FakePerson(discord, guild_id=server)
        await registry.handle(read(person.press("Explain", message)))

    assert shown(discord) == [
        ("This is turned off in this server.", True),
        ("About <@7>", False),
        ("About <@7>", False),
    ]


async def test_shared_values_and_error_handlers_work_as_for_commands(
    discord, rest, ada
) -> None:
    values = shared.Values()
    registry = components.ComponentRegistry(rest, shared=values)

    @components.button("x", "Go", Target)
    async def go(
        context: interactions.Context,
        state: Target,
        text: shared.Shared[str],
    ) -> None:
        raise RuntimeError(text)

    @go.handles_errors
    async def explain(
        context: interactions.Context,
        error: Exception,
        number: shared.Shared[int],
    ) -> None:
        await context.respond(f"{error} {number}", private=True)
        raise error

    @registry.handles_errors
    async def last(
        context: interactions.Context,
        error: Exception,
        share: shared.Shared[float],
    ) -> None:
        await context.respond(f"{error} {share}", private=True)

    registry.add(go)
    missing = registry.list_missing()
    values.put(str, "five")
    values.put(int, 5)
    values.put(float, 0.5)

    assert [("The button 'x'" in one, "last" in one) for one in missing] == [
        (True, False),
        (True, False),
        (False, True),
    ]
    assert registry.list_missing() == []
    message = await post(discord, rest, go.build(TARGET))
    await registry.handle(read(ada.press("Go", message)))
    assert shown(discord) == [("five 5", True), ("five 0.5", True)]


async def test_two_people_never_share_what_a_click_writes_to_self(
    discord, rest, registry, ada, bob
) -> None:
    both = asyncio.Barrier(2)

    class Careless(components.Button[Target]):
        name = "careless"
        label = "Go"
        state_type = Target

        @override
        async def click(
            self, context: interactions.Context, state: Target
        ) -> None:
            self.person = context.user.username
            await both.wait()
            await context.respond(self.person)

    registry.add(Careless())
    message = await post(discord, rest, Careless.build(TARGET))
    async with asyncio.timeout(5):
        await asyncio.gather(
            *(
                registry.handle(read(person.press("Go", message)))
                for person in (ada, bob)
            )
        )

    assert sorted(shown(discord)) == [("ada", False), ("bob", False)]


async def test_the_whole_name_counts_and_not_only_its_start(
    discord, rest, registry, ada
) -> None:
    seen: list[str] = []

    def make(name: str) -> components.FunctionButton[components.Empty]:
        @components.button(name, name, components.Empty)
        async def note(context: interactions.Context, state) -> None:
            seen.append(name)

        return note

    names = ["note", "note-yes", "note_yes", "NOTE", "not"]
    buttons = [make(name) for name in names]
    for button in buttons:
        registry.add(button)
    message = await post(
        discord, rest, *(each.build(components.Empty()) for each in buttons)
    )
    for name in names:
        await registry.handle(read(ada.press(name, message)))

    assert seen == names


async def test_the_registry_leaves_alone_what_it_does_not_know(
    discord, rest, registry, ada, caplog
) -> None:
    caplog.set_level("DEBUG", logger="phobos.components")
    registry.add(Explain())
    discord.commands = [{"type": 1, "name": "x", "description": "x"}]
    renamed = Explain.build(TARGET).custom_id.replace("report", "other")
    message = await post(discord, rest, Explain.build(TARGET))

    await registry.handle(read(ada.use("x")))
    assert caplog.messages == []
    await registry.handle(read(ada.click("private words~yes", message)))
    await registry.handle(read(ada.click("report-explain", message)))
    await registry.handle(read(ada.click(renamed, message)))

    # Other code may wait for these clicks, so nobody answers them. The
    # log has a trace, but not the data.
    assert discord.answers == {}
    foreign = "Someone used a button or a form that is not from Phobos."
    assert caplog.messages[:2] == [foreign, foreign]
    assert "'other-explain', but this registry" in caplog.messages[2]
    assert [record.levelname for record in caplog.records] == [
        *("INFO", "INFO", "WARNING")
    ]


async def test_a_removed_button_is_gone_and_its_name_is_free(
    discord, rest, registry, ada
) -> None:
    remove = registry.add(Explain())
    remove()
    registry.add(Explain())
    remove()  # The second call must not remove the new one.

    message = await post(discord, rest, Explain.build(TARGET))
    await registry.handle(read(ada.press("Explain", message)))

    assert len(shown(discord)) == 1


async def test_a_name_that_now_means_something_else_is_out_of_date(
    discord, rest, registry, ada, caplog
) -> None:
    class NewColor(Color):
        name = "report-explain"

    class NewExplain(Explain):
        name = "color"

    class NewQuiz(Book):
        name = "quiz"

    class NewForm(components.Form[Target]):
        name = "book"
        title = "Book"
        state_type = Target
        note = components.TextField("Note")

        @override
        async def submit(self, context, state) -> None: ...

    for new in (NewColor(), NewExplain(), NewQuiz(), NewForm()):
        registry.add(new)
    message = await post(discord, rest, Explain.build(TARGET))
    await registry.handle(read(ada.press("Explain", message)))
    for menu, label in (
        (Color.build(TARGET), "Red"),
        (Quiz.build(components.Empty(), choices=["one"]), "one"),
    ):
        message = await post(discord, rest, menu)
        await registry.handle(read(ada.pick(message, label)))
    await registry.handle(read(ada.click("book~", message)))

    assert shown(discord) == [
        ("This menu is out of date.", True),
        ("This button is out of date.", True),
        ("This button is out of date.", True),
        ("This form is out of date.", True),
    ]
    assert caplog.text.count("It was something else before.") == 4


async def test_commands_and_buttons_share_one_stream_of_events(
    discord, rest, registry, ada
) -> None:
    @commands.command("ask", "Asks")
    async def ask(context: interactions.Context) -> None:
        row = layouts.row(Explain.build(TARGET))
        await context.respond("Sure?", components=[row])

    slash = commands.CommandRegistry(rest)
    slash.add(ask)
    registry.add(Explain())
    await rest.set_commands(9, slash.payload())

    async def handle(raw: dict) -> None:
        for each in (slash, registry):
            await each.handle(read(raw))

    await handle(ada.use("ask"))
    await handle(ada.press("Explain", ada.answer["message"]))

    assert shown(discord) == [("About <@7>", False)]


# Menus.


class Color(components.Menu[Target]):
    name = "color"
    placeholder = "Pick a colour"
    choices: Mapping[str, str] = {"Red": "r", "Blue": "b"}
    state_type = Target

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: Target,
        values: Sequence[str],
    ) -> None:
        await context.update(f"{state.user_id} picked {values[0]}")


async def test_a_menu_returns_what_was_picked(
    discord, rest, registry, ada
) -> None:
    registry.add(Color())

    message = await post(discord, rest, Color.build(TARGET))
    await registry.handle(read(ada.pick(message, "Blue")))

    assert ada.answer["message"]["content"] == "7 picked b"


async def test_a_menu_works_in_a_new_process(discord, rest, ada) -> None:
    message = await post(discord, rest, Color.build(TARGET))

    await click_in_a_new_process(discord, ada.pick(message, "Red"))

    assert ada.answer["message"]["content"] == "7 picked r"


class Quiz(components.Menu[components.Empty]):
    """Its choices come from somewhere else."""

    name = "quiz"
    max_values = 3
    state_type = components.Empty

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.respond(" ".join(values))


def fold(*parts: models.Component) -> models.Collapsible:
    """Hides parts under the second of two titles."""
    first = models.CollapsibleItem(
        label="Rules", components=(layouts.text("Pick two."),)
    )
    second = models.CollapsibleItem(label="Quiz", components=parts)
    return models.Collapsible(items=(first, second))


@pytest.mark.parametrize(
    "place",
    [
        layouts.layout,
        lambda row: layouts.layout(layouts.box(row)),
        lambda row: layouts.layout(fold(row)),
        lambda row: layouts.layout(layouts.box(fold(row))),
    ],
)
async def test_a_menu_can_get_its_choices_when_it_is_built(
    discord, rest, registry, ada, place
) -> None:
    registry.add(Quiz())
    menu = Quiz.build(components.Empty(), choices=["one", "two"])
    await rest.send(5, place(layouts.row(menu)))
    (message,) = discord.channels[5]

    await registry.handle(read(ada.pick(message, "two", "one")))
    for wrong in (["three"], ["one", "one"]):
        raw = ada.pick(message, "two")
        raw["data"]["values"] = wrong
        await registry.handle(read(raw))

    assert isinstance(menu, models.StringSelect)
    assert menu.max_values == 2  # There are only two to pick.
    assert shown(discord) == [
        ("two one", False),
        ("This menu is out of date.", True),
        ("This menu is out of date.", True),
    ]


@pytest.mark.parametrize(
    "values", [["g"], ["Red"], [], ["r", "b"], ["r", "r"], [""]]
)
async def test_what_the_menu_does_not_offer_never_reaches_the_code(
    discord, rest, ada, values, caplog
) -> None:
    registry = components.ComponentRegistry(rest)
    registry.add(Color())
    message = await post(discord, rest, Color.build(TARGET))

    raw = ada.pick(message, "Red")
    raw["data"]["values"] = values
    await registry.handle(read(raw))

    assert shown(discord) == [("This menu is out of date.", True)]
    assert "It does not offer this." in caplog.text


async def test_a_choice_that_is_gone_is_out_of_date(
    discord, rest, registry, ada
) -> None:
    class Less(Color):
        choices: Mapping[str, str] = {"Red": "r"}

    registry.add(Less())
    message = await post(discord, rest, Color.build(TARGET))
    await registry.handle(read(ada.pick(message, "Blue")))

    assert shown(discord) == [("This menu is out of date.", True)]


async def test_a_menu_does_not_offer_what_the_one_beside_it_offers(
    discord, rest, registry, ada
) -> None:
    class Other(Quiz):
        name = "other"

    registry.add(Quiz())
    message = await post(
        discord,
        rest,
        Other.build(components.Empty(), choices=["one"]),
        Quiz.build(components.Empty(), choices=["two"]),
    )

    for value in ("one", "two"):
        raw = ada.click("quiz~", message)
        raw["data"] |= {"component_type": 3, "values": [value]}
        await registry.handle(read(raw))

    assert shown(discord) == [
        ("This menu is out of date.", True),
        ("two", False),
    ]


PERSON = {"id": "70", "username": "eve"}
OTHER = {"id": "71", "username": "dan"}
ROLE = {"id": "80", "name": "Admin"}
CHANNEL = {"id": "90", "type": 0, "name": "general", "permissions": "0"}


@pytest.mark.parametrize(
    "case",
    [
        ("USER", [OTHER, PERSON], ("71 70", ["dan", "eve"], [], [])),
        ("ROLE", [ROLE], ("80", [], ["Admin"], [])),
        ("MENTIONABLE", [ROLE, PERSON], ("80 70", ["eve"], ["Admin"], [])),
        ("CHANNEL", [CHANNEL], ("90", [], [], ["general"])),
    ],
)
async def test_people_roles_and_channels_arrive_as_they_are(
    discord, rest, registry, ada, case
) -> None:
    kind, picked, expected = case
    got = []

    class Pick(components.Menu[components.Empty]):
        name = "pick"
        max_values = 2
        state_type = components.Empty

        @override
        async def pick(self, context, state, values) -> None:
            got.append(
                (
                    " ".join(values),
                    [user.username for user in self.users],
                    [role.name for role in self.roles],
                    [channel.name for channel in self.channels],
                )
            )

    Pick.kind = components.MenuKind[kind]
    registry.add(Pick())
    message = await post(discord, rest, Pick.build(components.Empty()))
    raw = ada.pick(message, *picked)
    for name, objects in raw["data"]["resolved"].items():
        # Discord promises no order, only `values` has the right one.
        raw["data"]["resolved"][name] = dict(sorted(objects.items()))
    await registry.handle(read(raw))
    raw = ada.pick(message, *picked)
    del raw["data"]["resolved"]
    await registry.handle(read(raw))
    raw = ada.pick(message, *picked)
    raw["data"]["values"][0] = "everyone"
    await registry.handle(read(raw))

    assert got == [expected]
    assert shown(discord) == [("This menu is out of date.", True)] * 2


@pytest.mark.parametrize("kind", ["TEXT", "USER"])
async def test_a_menu_can_be_left_empty(
    discord, rest, registry, ada, kind
) -> None:
    got = []

    class Maybe(components.Menu[components.Empty]):
        name = "maybe"
        kind = components.MenuKind.TEXT
        choices: Sequence[str] = ("a", "b")
        min_values = 0
        state_type = components.Empty

        @override
        async def pick(self, context, state, values) -> None:
            got.append(values)

    if kind == "USER":
        Maybe.kind, Maybe.choices = components.MenuKind.USER, ()
    registry.add(Maybe())
    message = await post(discord, rest, Maybe.build(components.Empty()))
    await registry.handle(read(ada.pick(message)))

    assert got == [[]]


async def test_nobody_goes_missing_from_what_was_picked(
    discord, rest, registry, ada, caplog
) -> None:
    class Team(components.Menu[components.Empty]):
        name = "team"
        kind = components.MenuKind.USER
        max_values = 2
        state_type = components.Empty

        @override
        async def pick(self, context, state, values) -> None:
            raise AssertionError("One of the two is missing")

    registry.add(Team())
    message = await post(discord, rest, Team.build(components.Empty()))
    raw = ada.pick(message, PERSON, OTHER)
    del raw["data"]["resolved"]["users"]["71"]
    await registry.handle(read(raw))

    assert shown(discord) == [("This menu is out of date.", True)]


# Pages.


class Book(components.Pages):
    name = "book"
    texts: Sequence[str] = ("One", "Two", "Three")

    @override
    async def count(self) -> int:
        return len(self.texts)

    @override
    async def show(self, number: int) -> str:
        return self.texts[number]


def grey(message: dict) -> dict[str, bool]:
    """Returns whether each button is grey."""
    (row,) = message["components"]
    return {
        one["label"]: one.get("disabled", False) for one in row["components"]
    }


async def open_book(rest, ada, book: components.Pages) -> dict:
    """Opens pages with a slash command."""
    context = interactions.InteractionContext(read(ada.use("help")), rest)
    await book.open(context)
    return ada.answer["message"]


@pytest.fixture
def help_command(discord) -> None:
    discord.commands = [{"type": 1, "name": "help", "description": "Help"}]


@pytest.mark.usefixtures("help_command")
async def test_pages_turn_and_stop_at_both_ends(
    discord, rest, registry, ada
) -> None:
    registry.add(Book())
    message = await open_book(rest, ada, Book())
    seen = [(message["content"], grey(message))]

    for label in ("Next", "Next", "Back", "Back"):
        await registry.handle(read(ada.press(label, message)))
        message = ada.answer["message"]
        seen.append((message["content"], grey(message)))

    first = ("One", {"Back": True, "Next": False})
    second = ("Two", {"Back": False, "Next": False})
    last = ("Three", {"Back": False, "Next": True})
    assert seen == [first, second, last, second, first]


@pytest.mark.usefixtures("help_command")
async def test_pages_turn_in_a_new_process(discord, rest, ada) -> None:
    message = await open_book(rest, ada, Book())

    await click_in_a_new_process(discord, ada.press("Next", message))

    assert ada.answer["message"]["content"] == "Two"


@pytest.mark.parametrize(
    "case",
    [
        ("book~AddpRpIBzxEiEPR96YEV", "Two"),
        ("book~AddpRpL_zxEiEPR96YEV", "One"),
        ("book~AddpRpJjzxEiEPR96YEV", "Three"),
    ],
    ids=["second", "invented", "gone"],
)
async def test_the_pages_of_old_messages_still_turn(
    discord, rest, registry, ada, case
) -> None:
    # Old messages hold exactly this. If this test fails, their pages do
    # not turn any more after an update of Phobos.
    custom_id, text = case
    ada.id = 1234567890123456789
    registry.add(Book())
    message = await post(discord, rest, Explain.build(TARGET))

    await registry.handle(read(ada.click(custom_id, message)))

    assert ada.answer["message"]["content"] == text


async def turn(registry, person, label: str, message: dict) -> str:
    """Turns a page, and returns the text after that."""
    await registry.handle(read(person.press(label, message)))
    return person.answer["message"]["content"]


@pytest.mark.usefixtures("help_command")
async def test_pages_can_become_more_or_fewer_after_they_were_opened(
    discord, rest, registry, ada
) -> None:
    book = Book()
    registry.add(book)
    message = await open_book(rest, ada, Book())
    await turn(registry, ada, "Next", message)
    second = ada.answer["message"]

    book.texts = ("Only",)  # "Next" leads to a page that is gone.
    assert await turn(registry, ada, "Next", second) == "Only"
    assert grey(ada.answer["message"]) == {"Back": True, "Next": True}

    book.texts = ("1", "2", "3", "4")
    assert await turn(registry, ada, "Next", second) == "3"
    assert grey(ada.answer["message"]) == {"Back": False, "Next": False}

    book.texts = ()
    await registry.handle(read(ada.press("Next", second)))
    assert shown(discord) == [("There is nothing to show.", True)]


@pytest.mark.usefixtures("help_command")
async def test_only_the_person_who_opened_the_pages_can_turn_them(
    discord, rest, registry, ada, bob
) -> None:
    registry.add(Book())
    message = await open_book(rest, ada, Book())

    await registry.handle(read(bob.press("Next", message)))

    text = "Only the person who opened this can turn the pages."
    assert shown(discord) == [(text, True)]
    assert await turn(registry, ada, "Next", message) == "Two"


@pytest.mark.usefixtures("help_command")
async def test_pages_can_be_for_everyone_and_know_who_opened_them(
    discord, rest, registry, ada, bob
) -> None:
    class Notes(Book):
        for_everyone = True
        next_label = "More"

        @override
        async def show(self, number: int) -> layouts.Message:
            text = f"{self.opener_id == ada.id} {number}"
            return layouts.layout(layouts.text(text))

    registry.add(Notes())
    message = await open_book(rest, ada, Notes())
    await registry.handle(read(bob.press("More", message)))

    text, row = bob.answer["message"]["components"]
    assert text["content"] == "True 1"
    assert [one["label"] for one in row["components"]] == ["Back", "More"]


@pytest.mark.usefixtures("help_command")
async def test_a_page_keeps_its_own_buttons_and_can_be_private(
    discord, rest, ada
) -> None:
    class Notes(Book):
        ephemeral = True

        @override
        async def show(self, number: int) -> layouts.Message:
            row = layouts.row(Explain.build(TARGET))
            embed = layouts.Embed(title="Note")
            return layouts.Message(embeds=[embed], components=[row])

    message = await open_book(rest, ada, Notes())

    assert message["flags"] == PRIVATE
    assert message["embeds"][0]["title"] == "Note"
    labels = [
        [one["label"] for one in row["components"]]
        for row in message["components"]
    ]
    assert labels == [["Explain"], ["Back", "Next"]]


@pytest.mark.usefixtures("help_command")
async def test_a_page_can_be_only_an_embed(rest, ada) -> None:
    class Cards(Book):
        @override
        async def show(self, number: int) -> layouts.Embed:
            return layouts.Embed(f"Page {number}")

    message = await open_book(rest, ada, Cards())

    assert message["embeds"] == [{"title": "Page 0"}]
    assert len(message["components"]) == 1


async def answer_help(discord, rest, ada, book, **settings) -> None:
    """Opens pages with a real command."""

    @commands.command("help", "Help", **settings)
    async def help_people(context: interactions.Context) -> None:
        await book.open(context)

    slash = commands.CommandRegistry(rest)
    slash.add(help_people)
    await rest.set_commands(9, slash.payload())
    await slash.handle(read(ada.use("help")))


async def test_pages_stay_private_in_a_private_command(
    discord, rest, ada
) -> None:
    await answer_help(discord, rest, ada, Book(), ephemeral=True)

    assert ada.answer["message"]["content"] == "One"
    assert ada.answer["message"]["flags"] == PRIVATE
    assert discord.public == []


async def test_a_check_of_the_pages_guards_the_first_one_too(
    discord, rest, ada
) -> None:
    class Secret(Book):
        checks = (refuse,)

    await answer_help(discord, rest, ada, Secret())

    assert ada.answer["message"]["content"] == "This is not your note."
    assert ada.answer["message"]["flags"] == PRIVATE
    assert discord.public == []


async def test_a_hook_of_the_pages_runs_around_every_page(
    discord, rest, registry, ada
) -> None:
    order: list[str] = []

    @hooks.hook
    async def around(context: interactions.Context) -> AsyncIterator[None]:
        order.append("starts")
        yield
        order.append("ends")

    class Loud(Book):
        hooks = (around,)

        @override
        async def show(self, number: int) -> str:
            order.append(f"page {number}")
            return "x"

    registry.add(Loud())
    await answer_help(discord, rest, ada, Loud())
    await registry.handle(read(ada.press("Next", ada.answer["message"])))

    assert order == ["starts", "page 0", "ends", "starts", "page 1", "ends"]


async def test_pages_can_be_opened_in_chat(
    discord, rest, registry, ada
) -> None:
    registry.add(Book())
    raw = json.dumps(ada.write("!help")).encode()
    event = events.decode("MESSAGE_CREATE", raw)
    assert isinstance(event, events.MessageCreate)

    await Book().open(chat.ChatContext(event, rest))
    message = discord.channels[5][-1]

    assert message["content"] == "One"
    assert await turn(registry, ada, "Next", message) == "Two"


@pytest.mark.usefixtures("help_command")
async def test_one_object_can_open_pages_for_two_people(
    discord, rest, registry, ada, bob
) -> None:
    book = Book()
    registry.add(book)
    first = await open_book(rest, ada, book)
    second = await open_book(rest, bob, book)

    assert await turn(registry, ada, "Next", first) == "Two"
    assert await turn(registry, bob, "Next", second) == "Two"
    assert not hasattr(book, "opener_id")
