"""Buttons and forms without a state, and how one button can look."""

from collections.abc import Sequence
from typing import Any, override

import pytest

from interactions import clicks
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import shared

Context = interactions.Context
TARGET = clicks.TARGET
WHY = {"why": components.TextField("Why?")}


class Ledger:
    """A shared value."""

    owner = "ada"


class Yes(components.Button[components.Empty]):
    """Has no `state_type`, because it carries nothing."""

    name = "yes"
    label = "Yes"

    @override
    async def click(self, context: Context, state: components.Empty) -> None:
        assert state == components.Empty()
        await context.respond("From a class")


@components.button("yes", "Yes")
async def yes(context: Context) -> None:
    await context.respond("From a function")


@components.button("yes", "Yes", components.Empty)
async def as_before(context: Context, state: components.Empty) -> None:
    assert state == components.Empty()
    await context.respond("As in 0.0.3")


@components.button("yes", "Yes")
async def with_ledger(context: Context, ledger: shared.Shared[Ledger]) -> None:
    await context.respond(f"For {ledger.owner}")


# Without a state.


@pytest.mark.parametrize(
    ("button", "answer"),
    [
        (Yes(), "From a class"),
        (yes, "From a function"),
        (as_before, "As in 0.0.3"),
        (with_ledger, "For ada"),
    ],
)
async def test_a_button_needs_no_state(
    discord, rest, ada, button, answer
) -> None:
    values = shared.Values()
    values.put(Ledger, Ledger())
    registry = components.ComponentRegistry(rest, shared=values)
    registry.add(button)

    for made in (button.build(), button.build(components.Empty())):
        message = await clicks.post(discord, rest, made)
        await clicks.press(registry, ada, "Yes", message)

    assert clicks.shown(discord) == [(answer, False)] * 2


async def test_a_form_needs_no_state(discord, rest, registry, ada) -> None:
    @components.form("why", "Why?", fields=WHY)
    async def short(context: Context, why: str) -> None:
        await context.respond(f"Short: {why}")

    @components.form("why-2", "Why?", components.Empty, fields=WHY)
    async def before(
        context: Context, state: components.Empty, why: str
    ) -> None:
        await context.respond(f"Before: {why}")

    class Why(components.Form[components.Empty]):
        name = "why-3"
        title = "Why?"
        why = components.TextField("Why?")

        @override
        async def submit(
            self, context: Context, state: components.Empty
        ) -> None:
            await context.respond(f"Class: {self.why}")

    for form in (short, before, Why()):
        registry.add(form)
        context = interactions.InteractionContext(
            clicks.read(ada.use("open")), rest
        )
        await context.open_form(form.build())
        await registry.handle(clicks.read(ada.fill(why="So")))

        answer = ada.answer["message"]["content"]
        assert answer.endswith(": So")


async def test_a_form_can_ask_for_a_state(
    discord, rest, registry, ada
) -> None:
    """The state comes by its place, and an answer by its name."""

    @components.form("x", "X", clicks.Target, fields={"state": WHY["why"]})
    async def odd(context: Context, target: clicks.Target, state: str) -> None:
        await context.respond(f"{target.user_id}: {state}")

    registry.add(odd)
    context = interactions.InteractionContext(
        clicks.read(ada.use("open")), rest
    )
    await context.open_form(odd.build(TARGET))
    await registry.handle(clicks.read(ada.fill(state="Texas")))

    assert ada.answer["message"]["content"] == "7: Texas"


class Explain(components.Button[clicks.Target]):
    name = "explain"
    label = "Explain"
    state_type = clicks.Target

    @override
    async def click(self, context: Context, state: clicks.Target) -> None: ...


@components.form("reason", "Why?", clicks.Target, fields=WHY)
async def reason(context: Context, state: clicks.Target, why: str) -> None: ...


@pytest.mark.parametrize(
    ("made", "who"),
    [
        (Explain, "The button 'explain'"),
        (Explain(), "The button 'explain'"),
        (reason, "The form 'reason'"),
    ],
)
def test_a_state_that_is_missing_is_loud(made, who) -> None:
    for left_out in ((), (None,)):
        with pytest.raises(errors.ComponentError) as caught:
            made.build(*left_out)

        assert str(caught.value) == (
            f"{who} carries a state. Give it to build, such as "
            "build(Target(...))."
        )


def test_a_state_for_a_button_without_one_is_refused() -> None:
    for button in (yes, Yes):
        with pytest.raises(errors.ComponentError, match="takes the state Emp"):
            button.build(TARGET)


def test_brackets_and_state_type_must_agree(registry) -> None:
    class Forgot(components.Button[clicks.Target]):
        name = "forgot"
        label = "Go"

        @override
        async def click(
            self, context: Context, state: clicks.Target
        ) -> None: ...

    class Below(Forgot):
        """The brackets stand in the class above."""

    class Plain(components.Form[clicks.Target]):
        name = "plain"
        title = "Plain"
        why = components.TextField("Why?")

        @override
        async def submit(
            self, context: Context, state: clicks.Target
        ) -> None: ...

    for wrong in (Forgot, Below, Plain):
        with pytest.raises(errors.ComponentError) as caught:
            registry.add(wrong())
        assert str(caught.value) == (
            f"{wrong.__name__}: it has Target in its brackets, but it has no "
            "state_type. Write state_type = Target into the class too."
        )


async def test_brackets_can_stay_open_until_a_class_fills_them(
    discord, rest, registry, ada
) -> None:
    class Loud[S: models.Model](components.Button[S]):
        """Somebody's own base class for many buttons."""

        label = "Loud"

        @override
        async def click(self, context: Context, state: S) -> None:
            await context.respond(type(state).__name__)

    class About(Loud[clicks.Target]):
        name = "about"
        state_type = clicks.Target

    class Nothing(Loud[components.Empty]):
        name = "nothing"

    class Forgot(Loud[clicks.Target]):
        name = "forgot"

    registry.add(About())
    registry.add(Nothing())
    with pytest.raises(errors.ComponentError, match="it has Target in its"):
        registry.add(Forgot())
    for button in (About.build(TARGET), Nothing.build()):
        message = await clicks.post(discord, rest, button)
        await clicks.press(registry, ada, "Loud", message)

    assert clicks.shown(discord) == [("Target", False), ("Empty", False)]


# A function that wants something else.


def test_a_state_that_the_decorator_does_not_name_is_refused() -> None:
    async def typed(context: Context, state: clicks.Target) -> None: ...

    async def later(
        context: Context, why: str, target: clicks.Target
    ) -> None: ...

    async def empty(context: Context, state: components.Empty) -> None: ...

    async def bare(context, state) -> None: ...

    def not_async(context: Context) -> None: ...

    async def optional(
        context: Context, target: clicks.Target | None = None
    ) -> None: ...

    button = components.button("x", "X")
    form = components.form("x", "X", fields=WHY)
    cases: list[tuple[Any, Any, str]] = [
        (
            button,
            typed,
            "typed: it wants the state Target, but the decorator names none. "
            "Write Target into the decorator too, as the third one.",
        ),
        (form, later, "later: it wants the state Target, but the decorator"),
        (button, empty, "empty: it wants the state Empty, but the decorator"),
        (button, not_async, "not_async: write it with async def"),
        (button, optional, "optional: it wants the state Target, but the"),
        (button, bare, "bare: nothing fills 'state'. If it is the state, "),
    ]
    for decorate, function, expected in cases:
        with pytest.raises(errors.SignatureError) as caught:
            decorate(function)
        assert str(caught.value).startswith(expected)


def test_a_shared_model_is_no_state() -> None:
    async def fine(
        context: Context, target: shared.Shared[clicks.Target]
    ) -> None: ...

    async def also_fine(context: Context, number=5) -> None: ...

    decorate: Any = components.button("x", "X")
    for function in (fine, also_fine):
        assert decorate(function).build().custom_id == "x~"


# How one button looks.


def test_one_button_can_have_another_label_or_be_grey() -> None:
    for button in (yes, Yes):
        usual = button.build()
        other = button.build(label="Yes, 5 coins", disabled=True)

        assert (usual.label, usual.disabled) == ("Yes", False)
        assert (other.label, other.disabled) == ("Yes, 5 coins", True)
        assert other.custom_id == usual.custom_id


def test_a_label_that_is_too_long_fails_when_the_message_goes_out() -> None:
    row = layouts.row(yes.build(label="a" * 81))

    with pytest.raises(errors.InvalidMessageError, match="80"):
        layouts.check(layouts.Message(components=[row]))


CAT = models.PartialEmoji(id=models.Snowflake(123), name="cat")


@pytest.mark.parametrize(
    ("emoji", "expected"),
    [
        ("\N{BLACK HEART SUIT}", (None, "\N{BLACK HEART SUIT}", False)),
        ("<:cat:123>", (123, "cat", False)),
        ("<a:dance_2:9007>", (9007, "dance_2", True)),
        (CAT, (123, "cat", False)),
        (models.Emoji(id=models.Snowflake(5), name="x"), (5, "x", False)),
    ],
)
def test_an_emoji_stands_before_the_label(registry, emoji, expected) -> None:
    @components.button("a", "Go", emoji=emoji)
    async def go(context: Context) -> None: ...

    @components.button("b", "", emoji=emoji)
    async def alone(context: Context) -> None: ...

    class Go(Yes):
        name = "c"

    Go.emoji = emoji
    for button in (go, alone, Go()):
        registry.add(button)
        made = button.build().emoji
        assert made is not None
        assert (made.id, made.name, made.animated) == expected
        assert type(made) is models.PartialEmoji

    assert alone.build().label is None


@pytest.mark.parametrize(
    "wrong",
    [
        ":cat:",
        "cat",
        "",
        "<:cat:>",
        "<:cat:12",
        "<:cat:123> ",
        "\N{BLACK HEART SUIT} ",
        "\N{BLACK HEART SUIT} \N{BLACK HEART SUIT}",
        5,
        models.PartialEmoji(),
    ],
)
def test_an_emoji_that_discord_would_refuse_is_loud(registry, wrong) -> None:
    decorate: Any = components.button("go", "Go", emoji=wrong)

    @decorate
    async def go(context: Context) -> None: ...

    with pytest.raises(errors.ComponentError, match=r"^go: .*emoji"):
        registry.add(go)
    with pytest.raises(errors.ComponentError, match=r"^The button 'go' c"):
        go.build()


def test_a_button_needs_something_to_see(registry) -> None:
    @components.button("go", "")
    async def go(context: Context) -> None: ...

    with pytest.raises(errors.ComponentError, match=r"^go: it needs a label"):
        registry.add(go)
    with pytest.raises(errors.ComponentError, match="it needs a label"):
        go.build()
    with pytest.raises(errors.ComponentError, match="it needs a label"):
        yes.build(label="")

    assert go.build(label="Now").label == "Now"


# Names that Phobos does not read.


@pytest.mark.parametrize(
    ("name", "advice"),
    [
        ("disabled", "Write build(..., disabled=True)."),
        ("custom_id", "Write name."),
        ("url", "Remove it, or give it a name of your own."),
        ("sku_id", "Remove it, or give it a name of your own."),
    ],
)
def test_a_name_that_only_discord_knows_is_refused(
    registry, name, advice
) -> None:
    above = type("Above", (Yes,), {name: "x"})
    below = type("Below", (above,), {})

    for wrong in (above, below):
        with pytest.raises(errors.ComponentError) as caught:
            registry.add(wrong())
        assert str(caught.value) == (
            f"{wrong.__name__}: Phobos does not read {name!r} here, so it "
            f"would do nothing. {advice}"
        )


def test_code_and_objects_can_use_every_name(registry) -> None:
    class Named(Yes):
        id = 5

        def __init__(self) -> None:
            self.url = "https://example.com"

        def disabled(self) -> bool:
            return False

        @property
        def custom_id(self) -> str:
            return "mine"

    registry.add(Named())


# A line in an overflow menu.


async def test_a_line_in_an_overflow_menu_is_a_button_too(
    discord, rest, registry, ada, bob
) -> None:
    registry.add(yes)
    lines = [
        models.MenuActionItem(
            label=label, custom_id=yes.build(only_for=owner).custom_id
        )
        for label, owner in (("Mine", ada.id), ("Yours", bob.id))
    ]
    menu = models.OverflowMenu(
        groups=(models.OverflowMenuGroup(components=tuple(lines)),)
    )
    await rest.send(5, layouts.layout(layouts.row(menu)))
    (message,) = discord.channels[5]

    await clicks.press(registry, ada, "Mine", message)
    await clicks.press(registry, ada, "Yours", message)

    assert clicks.shown(discord) == [
        ("From a function", False),
        ("This is not for you.", True),
    ]


async def test_a_menu_that_sends_a_click_is_out_of_date(
    discord, rest, registry, ada
) -> None:
    registry.add(yes)
    message = await clicks.post(discord, rest, yes.build())

    await registry.handle(clicks.read(ada.click("yes~", message, 3)))

    assert clicks.shown(discord) == [("This button is out of date.", True)]


async def test_a_cooldown_still_works_without_a_state(
    discord, rest, registry, ada
) -> None:
    @components.button("go", "Go", checks=[hooks.Cooldown(1, seconds=60)])
    async def go(context: Context) -> None:
        await context.respond("Yes")

    registry.add(go)
    message = await clicks.post(discord, rest, go.build())
    await clicks.press(registry, ada, "Go", message)
    await clicks.press(registry, ada, "Go", message)

    first, second = clicks.shown(discord)
    assert first == ("Yes", False)
    assert second[1]


async def nobody(context: interactions.Context) -> bool:
    return False


async def test_a_check_that_returns_false_refuses_every_kind(
    discord, rest, registry, ada
) -> None:
    @components.button("go", "Go", checks=[nobody])
    async def go(context: interactions.Context) -> None:
        await context.respond("Went")

    @components.menu("pet", "Pick", choices=["Cat"], checks=[nobody])
    async def pet(
        context: interactions.Context, picked: Sequence[str]
    ) -> None:
        await context.respond("Picked")

    fields = {"why": components.TextField("Why?")}

    @components.form("ask", "Ask", fields=fields, checks=[nobody])
    async def ask(context: interactions.Context, why: str) -> None:
        await context.respond("Asked")

    for one in (go, pet, ask):
        registry.add(one)

    message = await clicks.post(discord, rest, go.build(), pet.build())
    await clicks.press(registry, ada, "Go", message)
    await clicks.pick(registry, ada, message, "Cat")
    event = clicks.read(ada.use("open"))
    context = interactions.InteractionContext(event, rest)
    await context.open_form(ask.build())
    await registry.handle(clicks.read(ada.fill(why="Because")))

    refusal = ("You may not use this.", True)
    assert clicks.shown(discord) == [refusal] * 2
    form = ada.answer["message"]
    assert (form["content"], bool(form["flags"] & 64)) == refusal
