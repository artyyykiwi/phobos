"""A button that only one person may use, also after an update."""

from collections.abc import Sequence
import datetime
import enum
import re
from typing import Any, override

import pytest

from interactions import clicks
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import options

ADA = 1234567890123456789
STRANGER = ("This is not for you.", True)
OLD = ("This button is out of date.", True)


class Size(enum.StrEnum):
    SMALL = "s"


class Order(models.Model, frozen=True, kw_only=True):
    buyer_id: models.Snowflake
    coins: int
    size: Size = Size.SMALL
    note: str | None = None
    until: datetime.date = datetime.date(2026, 12, 31)


ORDER = Order(buyer_id=models.Snowflake(ADA), coins=5, note="Zoë")
DATA = "YSItX5XPESIQ9H3pgRUFpFpvw6uhc6oyMDI2LTEyLTMx"


@components.button("pay", "Pay", Order)
async def pay(context: interactions.Context, state: Order) -> None:
    assert state == ORDER
    await context.respond("Paid")


@components.button("yes", "Yes")
async def yes(context: interactions.Context) -> None:
    await context.respond("Done")


class Color(components.Menu[Order]):
    name = "Color_1"
    state_type = Order
    choices = ("red",)

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: Order,
        values: Sequence[str],
    ) -> None:
        assert state == ORDER
        await context.respond(values[0])


@components.form(
    "why-not", "Why?", Order, fields={"a": components.TextField("A")}
)
async def why(context: interactions.Context, state: Order, a: str) -> None:
    assert state == ORDER
    await context.respond(a)


# What stands in messages is a promise.


async def test_the_texts_of_version_0_0_3_are_still_the_same(
    discord, rest, registry, ada
) -> None:
    # These are from the real 0.0.3. If this test fails, the buttons on
    # old messages stop working after an update.
    assert pay.build(ORDER).custom_id == f"pay~{DATA}"
    assert Color.build(ORDER).custom_id == f"Color_1~{DATA}"
    assert why.build(ORDER).custom_id == f"why-not~{DATA}"
    assert yes.build().custom_id == "yes~"
    assert yes.build(components.Empty()).custom_id == "yes~"

    for component in (pay, yes):
        registry.add(component)
    message = await clicks.post(discord, rest, pay.build(ORDER))
    for custom_id in (f"pay~{DATA}", "yes~"):
        await registry.handle(clicks.read(ada.click(custom_id, message)))
    assert clicks.shown(discord) == [("Paid", False), ("Done", False)]


async def test_the_form_with_an_owner_never_changes_either(
    discord, rest, registry
) -> None:
    # From 0.0.4 on, old messages hold this too.
    assert yes.build(only_for=ADA).custom_id == "yes@ESIQ9H3pgRU"
    assert pay.build(ORDER, only_for=ADA).custom_id == f"pay@ESIQ9H3pgRU{DATA}"
    menu = Color.build(ORDER, only_for=ADA)
    assert menu.custom_id == f"Color_1@ESIQ9H3pgRU{DATA}"


@pytest.mark.parametrize("owner", [1, ADA, 2**63, 2**64 - 1])
def test_an_older_phobos_never_runs_a_button_with_an_owner(owner) -> None:
    """0.0.3 looks for the `~`, and takes what stands before as the name.

    Without one, it says that the button is not from Phobos. So nobody
    gets past a check that it does not know.
    """
    for button in (
        yes.build(only_for=owner),
        pay.build(ORDER, only_for=owner),
        Color.build(ORDER, only_for=owner),
    ):
        name, separator, _ = button.custom_id.partition("~")
        assert not separator
        assert re.fullmatch(r"[-\w]{1,32}", name, re.ASCII) is None


# Who may use it.


@pytest.mark.parametrize("carries", [True, False])
async def test_only_the_owner_can_click(
    discord, rest, registry, people, carries
) -> None:
    ada, bob = people
    registry.add(pay)
    registry.add(yes)
    owner = models.User(id=models.Snowflake(ada.id), username="ada")
    button = yes.build(only_for=owner)
    if carries:
        button = pay.build(ORDER, only_for=owner)
    message = await clicks.post(discord, rest, button)

    await clicks.press(registry, bob, button.label, message)
    assert clicks.shown(discord) == [STRANGER]
    await clicks.press(registry, ada, button.label, message)

    done = "Paid" if carries else "Done"
    assert clicks.shown(discord) == [STRANGER, (done, False)]


async def test_only_the_owner_can_pick(
    discord, rest, registry, ada, bob
) -> None:
    registry.add(Color())
    message = await clicks.post(
        discord, rest, Color.build(ORDER, only_for=ada.id)
    )

    await clicks.pick(registry, bob, message, "red")
    await clicks.pick(registry, ada, message, "red")

    assert clicks.shown(discord) == [STRANGER, ("red", False)]


async def test_a_stranger_spends_nothing_of_the_button(
    discord, rest, ada, bob
) -> None:
    ran: list[str] = []

    async def note(context: interactions.Context) -> None:
        ran.append(context.user.username)

    @hooks.hook
    async def around(context: interactions.Context):
        ran.append(f"hook for {context.user.username}")
        yield

    cooldown = hooks.Cooldown(1, seconds=60, by=hooks.everyone)

    @components.button("go", "Go", checks=[note, cooldown], hooks=[around])
    async def go(context: interactions.Context) -> None:
        await context.respond("Yes")

    @go.handles_errors
    async def explain(context: interactions.Context, error: Exception) -> None:
        ran.append("The error handler got a refusal")

    registry = components.ComponentRegistry(rest, checks=[note])
    registry.add(go, checks=[note], hooks=[around])
    message = await clicks.post(discord, rest, go.build(only_for=ada.id))

    await clicks.press(registry, bob, "Go", message)
    assert ran == []
    await clicks.press(registry, ada, "Go", message)

    assert ran == ["hook for ada"] * 2 + ["ada"] * 3
    assert clicks.shown(discord) == [STRANGER, ("Yes", False)]


async def test_a_plugin_waits_for_the_refusal_too(
    discord, rest, registry, ada, bob
) -> None:
    held: list[str] = []

    class Tracker:
        def hold(self):
            held.append("a use")
            return hooks.Surroundings().hold()

        def track(self, context):
            raise AssertionError("A stranger does not use it")

    registry.add(yes, tracker=Tracker())
    message = await clicks.post(discord, rest, yes.build(only_for=ada.id))
    await clicks.press(registry, bob, "Yes", message)

    assert held == ["a use"]
    assert clicks.shown(discord) == [STRANGER]


async def test_the_owner_still_has_to_pass_the_checks(
    discord, rest, registry, ada
) -> None:
    async def refuse(context: interactions.Context) -> None:
        raise errors.CheckFailedError("Not today.")

    registry.add(yes, checks=[refuse], is_enabled=lambda server: server == 20)
    message = await clicks.post(discord, rest, yes.build(only_for=ada.id))
    await clicks.press(registry, ada, "Yes", message)
    ada.guild_id = 21
    await clicks.press(registry, ada, "Yes", message)

    assert clicks.shown(discord) == [
        ("Not today.", True),
        ("This is turned off in this server.", True),
    ]


# A text that somebody changed.

GOOD = "yes@ESIQ9H3pgRU"


@pytest.mark.parametrize(
    "custom_id",
    [
        "yes@",
        "yes@~",
        "yes@A",
        GOOD[:-1],  # Cut.
        f"yes@{'A' * 10}~",
        "yes@ESIQ9H3pgRV",  # The same bytes, but Phobos never writes it.
        "yes@ESIQ9H3p+RU",
        "yes@ESIQ9H3p/RU",
        "yes@ESIQ9H3pgR=",
        "yes@ESIQ9H3 gRU",
        "yes@ESIQ9H3pgRé",
        "yes@!!!!!!!!!!!",
        f"{GOOD}A",
        f"{GOOD}~",
        f"{GOOD}@",
        f"{GOOD}\n",
    ],
)
async def test_a_changed_text_is_out_of_date(
    discord, rest, registry, ada, custom_id
) -> None:
    ada.id = ADA
    registry.add(yes)
    message = await clicks.post(discord, rest, pay.build(ORDER))

    await registry.handle(clicks.read(ada.click(custom_id, message)))

    assert clicks.shown(discord) == [OLD]


async def test_a_text_that_nobody_can_read_reaches_no_check(
    discord, rest, registry, ada, caplog
) -> None:
    ran = []

    async def note(context: interactions.Context) -> None:
        ran.append(context)

    registry.add(yes, checks=[note])
    message = await clicks.post(discord, rest, pay.build(ORDER))
    await registry.handle(clicks.read(ada.click("yes@abc", message)))

    assert ran == []
    (record,) = caplog.records
    assert record.message == (
        "Someone used an old button 'yes'. Nobody can read who it is for."
    )


async def test_a_stranger_learns_nothing_about_a_broken_button(
    discord, rest, registry, bob
) -> None:
    registry.add(pay)
    message = await clicks.post(discord, rest, yes.build())
    await registry.handle(
        clicks.read(bob.click("pay@ESIQ9H3pgRUbroken", message))
    )

    assert clicks.shown(discord) == [STRANGER]


async def test_an_unknown_button_with_an_owner_leaves_the_same_trace(
    discord, rest, registry, ada, caplog
) -> None:
    message = await clicks.post(discord, rest, yes.build(only_for=ada.id))
    await registry.handle(clicks.read(ada.press("Yes", message)))

    assert "the button or the form 'yes', but this registry" in caplog.text
    assert clicks.shown(discord) == []


# Who can be an owner.


def test_a_person_can_be_named_in_every_way(ada) -> None:
    user = models.User(id=models.Snowflake(ADA), username="ada")
    member = models.Member(user=user)
    ada.id = ADA
    author = clicks.read(ada.use("open")).member

    for owner in (user, member, ADA, user.id, options.UserId(ADA), author):
        assert yes.build(only_for=owner).custom_id == GOOD


@pytest.mark.parametrize(
    ("wrong", "expected"),
    [
        (None, "This is NoneType"),  # `context.member` in a direct message.
        (models.Member(), "This is NoneType"),
        (str(ADA), "This is str"),
        (True, "This is True"),
        (0, "This is 0"),
        (-5, "This is -5"),
        (2**64, "This is 18446744073709551616"),
        (5.0, "This is float"),
        (models.Role(id=models.Snowflake(5)), "This is Role"),
        ([ADA], "This is list"),
    ],
)
@pytest.mark.parametrize(
    ("build", "who"),
    [
        (yes.build, "The button 'yes'"),
        (lambda **more: pay.build(ORDER, **more), "The button 'pay'"),
        (lambda **more: Color.build(ORDER, **more), "The menu 'Color_1'"),
    ],
)
def test_something_else_as_the_owner_is_refused(
    build, who, wrong, expected
) -> None:
    # Above all, None must not mean everybody.
    with pytest.raises(errors.ComponentError) as caught:
        build(only_for=wrong)

    text = str(caught.value)
    assert text.startswith(f"{who}: only_for takes a models.User, a models.M")
    assert text.endswith(f"{expected}.")


def test_a_form_takes_no_owner() -> None:
    wrong: Any = {"only_for": ADA}

    with pytest.raises(TypeError, match="only_for"):
        why.build(ORDER, **wrong)


# The space.


class Note(models.Model, frozen=True, kw_only=True):
    text: str


@components.button("note", "Note", Note)
async def note(context: interactions.Context, state: Note) -> None: ...


def test_the_owner_takes_eleven_characters() -> None:
    alone = note.build(Note(text="a" * 55))
    owned = note.build(Note(text="a" * 55), only_for=ADA)

    assert len(owned.custom_id) - len(alone.custom_id) == 11
    assert len(owned.custom_id) == 99


def test_a_state_that_fits_only_without_the_owner_says_so() -> None:
    state = Note(text="a" * 58)
    assert len(note.build(state).custom_id) == 92

    with pytest.raises(errors.PayloadTooLargeError) as caught:
        note.build(state, only_for=ADA)

    text = str(caught.value)
    assert "a custom_id of 103 characters, but Discord allows 100" in text
    assert "The name takes 4 of them, and the Note 87." in text
    assert "The rest is for only_for." in text


# In the wrong place it would protect nothing.

BUILD = (
    " Give it to build, such as build(only_for=context.user). For always the "
    "same people, write checks=[hooks.OnlyFor(ID)]."
)
CHECKS = " For always the same people, write checks=[hooks.OnlyFor(ID)]."


class Yes(components.Button[components.Empty]):
    name = "yes"
    label = "Yes"

    @override
    async def click(
        self, context: interactions.Context, state: components.Empty
    ) -> None: ...


class Why(components.Form[components.Empty]):
    name = "why"
    title = "Why?"
    text = components.TextField("Text")

    @override
    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None: ...


class Help(components.Pages):
    name = "help"

    @override
    async def count(self) -> int:
        return 2

    @override
    async def show(self, number: int) -> str:
        return f"Page {number}"


@pytest.mark.parametrize(
    ("kind", "advice"),
    [(Yes, BUILD), (Color, BUILD), (Why, CHECKS), (Help, CHECKS)],
)
def test_a_class_cannot_name_the_owner(registry, kind, advice) -> None:
    class OnTheClass(kind):
        only_for = ADA

    class Below(OnTheClass):
        """Its parent has the mistake."""

    class OnSelf(kind):
        def __init__(self) -> None:
            super().__init__()
            self.only_for = models.User(id=models.Snowflake(ADA))

    for wrong in (OnTheClass, Below, OnSelf):
        with pytest.raises(errors.ComponentError) as caught:
            registry.add(wrong())
        assert str(caught.value) == (
            f"{wrong.__name__}: Phobos does not read only_for here, so "
            f"everybody could use it.{advice}"
        )
    registry.add(kind())


@pytest.mark.parametrize(
    ("kind", "advice"), [("button", BUILD), ("menu", BUILD), ("form", CHECKS)]
)
def test_a_decorator_cannot_name_the_owner_either(kind, advice) -> None:
    owner: dict[str, Any] = {"only_for": ADA}

    async def go(context: interactions.Context) -> None: ...

    async def pick(
        context: interactions.Context, picked: list[str]
    ) -> None: ...

    with pytest.raises(errors.CommandError) as caught:
        if kind == "button":
            components.button("x", "X", **owner)(go)
        elif kind == "form":
            components.form("x", "X", fields={}, **owner)(go)
        else:
            components.menu("x", choices=["a"], **owner)(pick)

    assert str(caught.value).endswith(
        f": there is no setting 'only_for'.{advice}"
    )


def test_code_of_your_own_can_have_this_name(registry) -> None:
    class Question(Why):
        only_for = components.TextField("Who is it for?")

    class Mine(Yes):
        def only_for(self) -> str:
            return "everybody"

    registry.add(Question())
    registry.add(Mine())


async def test_the_line_from_the_advice_works(
    discord, rest, registry, people
) -> None:
    ada, bob = people

    class Mine(Yes):
        checks = (hooks.OnlyFor(ada.id),)

        @override
        async def click(self, context, state) -> None:
            await context.respond("Done")

    registry.add(Mine())
    message = await clicks.post(discord, rest, Mine.build())

    await clicks.press(registry, bob, "Yes", message)
    await clicks.press(registry, ada, "Yes", message)

    assert clicks.shown(discord) == [STRANGER, ("Done", False)]
