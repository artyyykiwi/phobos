"""A mistake in a button, menu or form is loud, and it comes early."""

from collections.abc import Callable
import dataclasses
import re
from typing import Annotated, Any, NamedTuple, TypedDict, override

import msgspec
import pytest

from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import models


class NoCalls:
    """Sends nothing. These tests stop before that."""

    async def create_answer(self, *args, **more) -> None: ...

    async def edit_answer(self, *args, **more) -> None: ...

    async def delete_answer(self, *args, **more) -> None: ...

    async def send_follow_up(self, *args, **more) -> None: ...


@pytest.fixture
def registry() -> components.ComponentRegistry:
    return components.ComponentRegistry(NoCalls())


class Target(models.Model, frozen=True, kw_only=True):
    user_id: models.Snowflake


class Good(components.Button[components.Empty]):
    name = "good"
    label = "Good"
    state_type = components.Empty

    @override
    async def click(self, context, state) -> None: ...


class GoodMenu(components.Menu[components.Empty]):
    name = "good"
    choices = ("a", "b")
    state_type = components.Empty

    @override
    async def pick(self, context, state, values) -> None: ...


class GoodPages(components.Pages):
    name = "good"

    @override
    async def count(self) -> int:
        return 1

    @override
    async def show(self, number: int) -> str:
        return "x"


class GoodForm(components.Form[components.Empty]):
    name = "good"
    title = "Good"
    state_type = components.Empty
    why = components.TextField("Why?")

    @override
    async def submit(self, context, state) -> None: ...


GOOD = [Good, GoodMenu, GoodPages, GoodForm]


def change(kind: type, /, **changes: object) -> components.Component:
    """Returns an object of a class that differs in some places."""
    return type(f"Wrong{kind.__name__}", (kind,), changes)()


@pytest.mark.parametrize("kind", GOOD)
def test_the_good_ones_are_good(registry, kind) -> None:
    registry.add(kind())


def without(kind: type, name: str) -> components.Component:
    """Returns an object of a class that forgot something."""
    methods = {"click", "pick", "count", "show", "submit"}
    base = next(iter(kind.__bases__))
    body = {
        key: value
        for key, value in vars(kind).items()
        if key != name and (key in methods or not key.startswith("__"))
    }
    return type(f"Wrong{kind.__name__}", (base,), body)()


@pytest.mark.parametrize("kind", GOOD)
@pytest.mark.parametrize(
    "name", ["", "a b", "a~b", "~", "ä", "a" * 33, "a\n", "🎲", 5]
)
def test_a_wrong_name_is_refused(registry, kind, name) -> None:
    with pytest.raises(errors.ComponentError) as caught:
        registry.add(change(kind, name=name))

    text = str(caught.value)
    assert text.startswith(f"Wrong{kind.__name__}: {name!r} cannot be its")
    assert "Use 1 to 32 English letters" in text


@pytest.mark.parametrize(
    ("kind", "name", "expected"),
    [
        *((kind, "name", "'' cannot be its name") for kind in GOOD),
        (Good, "label", "it needs a label"),
        (Good, "state_type", "it has no state_type"),
        (GoodMenu, "state_type", "it has no state_type"),
        (GoodForm, "state_type", "it has no state_type"),
        (GoodForm, "title", "The title is empty"),
        (GoodForm, "why", "it has 0 fields"),
    ],
)
def test_what_is_missing_has_a_name(registry, kind, name, expected) -> None:
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(without(kind, name))


def plain(self, *args: object) -> None: ...


async def lonely(self) -> None:
    """Forgot everything that Phobos passes in."""


async def greedy(self, context, state, values, database) -> None:
    """Wants a shared value, as a function can."""


async def nobody(context: interactions.Context) -> None:
    """A check, so no hook."""


async def lonely_check() -> None: ...


@pytest.mark.parametrize(
    ("wrong", "expected"),
    [
        (lambda: change(Good, click=plain), "WrongGood.click: write it"),
        (lambda: change(Good, on_error=plain), "WrongGood.on_error: write"),
        (lambda: change(GoodMenu, pick=plain), "WrongGoodMenu.pick: write"),
        (lambda: change(GoodPages, count=plain), "WrongGoodPages.count: w"),
        (lambda: change(GoodPages, show=plain), "WrongGoodPages.show: wri"),
        (lambda: change(GoodForm, submit=plain), "WrongGoodForm.submit: w"),
        (lambda: change(Good, click=lonely), "WrongGood.click: it takes to"),
        (lambda: change(Good, on_error=lonely), "WrongGood.on_error: it ta"),
        (lambda: change(GoodMenu, pick=lonely), "WrongGoodMenu.pick: it t"),
        (lambda: change(GoodPages, count=greedy), "WrongGoodPages.count: it"),
        (lambda: change(GoodPages, show=lonely), "WrongGoodPages.show: it"),
        (lambda: change(GoodForm, submit=lonely), "WrongGoodForm.submit: i"),
        (lambda: change(Good, click=greedy), "for 'values' and 'databa"),
        (lambda: change(GoodMenu, pick=greedy), "asks for 'database', bu"),
        (lambda: change(GoodForm, submit=greedy), "or into __init__"),
        (
            lambda: change(Good, click=greedy),
            f"It is in {re.escape(__file__)}, line ",
        ),
        (lambda: change(Good, label="x" * 81), "button label: 81 charac"),
        (
            lambda: change(Good, style=components.ButtonStyle.LINK),
            "only when the style is PRIMARY",
        ),
        (lambda: change(Good, style="danger"), "only when the style is PRIMA"),
        (lambda: change(Good, state_type=int), "it has no state_type"),
        (lambda: change(GoodPages, next_label="x" * 81), "button label: 81"),
        (lambda: change(GoodMenu, placeholder="x" * 151), "placeholder: 151"),
        (lambda: change(GoodMenu, min_values=3, max_values=2), "picks: 3 to"),
        (lambda: change(GoodMenu, choices=["x"] * 2), "have the same value"),
        (lambda: change(GoodMenu, choices=[*"a" * 26]), "options: 26, the"),
        *(
            (
                lambda wrong=wrong: change(GoodMenu, choices=wrong),
                "choices must be a list of texts",
            )
            for wrong in ("red", [1], {"Red": 1}, {1: "r"}, 5, lambda _: [])
        ),
        (
            lambda: change(GoodMenu, kind=components.MenuKind.USER),
            "Discord fills this kind of menu, so remove its choices",
        ),
        (
            lambda: change(GoodMenu, choices=(), kind="USER"),
            "'USER' cannot be its kind",
        ),
        (
            lambda: change(
                GoodMenu,
                kind=components.MenuKind.USER,
                choices=(),
                max_values=26,
            ),
            "menu picks: 1 to 26",
        ),
        (lambda: change(GoodForm, title="x" * 46), "title has 46 characters"),
        (
            lambda: change(
                GoodForm,
                **{f"f{n}": components.TextField("x") for n in range(5)},
            ),
            "it has 6 fields, but Discord allows 1 to 5",
        ),
        (lambda: change(GoodForm, name=components.TextField("x")), "own 'nam"),
        (lambda: change(GoodForm, hooks=components.TextField("x")), "'hooks'"),
        (lambda: Good, "Add an object, such as Explain"),
        (lambda: "good", "'good' is no component"),
    ],
)
def test_a_mistake_is_loud_when_it_is_added(registry, wrong, expected) -> None:
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(wrong())


BUTTON = {"type": 3, "data": {"custom_id": "good~", "component_type": 2}}
MENU = {"type": 3, "data": {"custom_id": "good~", "component_type": 3}}
FORM = {"type": 5, "data": {"custom_id": "good~"}}


@pytest.mark.parametrize(
    ("kind", "name", "used"),
    [
        (Good, "click", BUTTON),
        (GoodMenu, "pick", MENU),
        (GoodPages, "count", BUTTON),
        (GoodPages, "show", BUTTON),
        (GoodForm, "submit", FORM),
    ],
)
async def test_who_reads_the_event_alone_may_pass_in_anything(
    registry, kind, name, used
) -> None:
    got = []

    async def receive(self, context, event) -> None:
        await getattr(self, name)(1, 2, 3, 4)

    async def take(self, a, b, c, d) -> None:
        got.append((a, b, c, d))

    registry.add(change(kind, **{"receive": receive, name: take}))
    raw = {"id": "1", "application_id": "9", "token": "x"} | used
    raw |= {"user": {"id": "7", "username": "ada"}}
    event = events.decode("INTERACTION_CREATE", models.encode(raw))
    await registry.handle(event)

    assert got == [(1, 2, 3, 4)]


@pytest.mark.parametrize("kind", GOOD)
@pytest.mark.parametrize(
    ("name", "wrong"),
    [("checks", hooks.Limit(1)), ("hooks", nobody), ("checks", lonely_check)],
)
def test_a_wrong_check_or_hook_is_refused(registry, kind, name, wrong) -> None:
    with pytest.raises(errors.CommandError, match="cannot be a "):
        registry.add(change(kind, **{name: [wrong]}))
    with pytest.raises(errors.CommandError, match="cannot be a "):
        registry.add(kind(), **{name: [wrong]})
    with pytest.raises(errors.CommandError, match="must be a list"):
        components.ComponentRegistry(NoCalls(), **{name: 5})


async def late_rule(guild_id: int) -> bool: ...


@pytest.mark.parametrize("kind", GOOD)
@pytest.mark.parametrize("rule", [late_rule, lambda: True, True])
def test_a_rule_that_could_not_work_is_refused(registry, kind, rule) -> None:
    with pytest.raises(errors.CommandError, match=r"Good\w*\.is_enabled: "):
        registry.add(kind(), is_enabled=rule)


@pytest.mark.parametrize("first", GOOD)
@pytest.mark.parametrize("second", GOOD)
def test_a_name_that_is_taken_names_both_places(
    registry, first, second
) -> None:
    registry.add(change(first))

    with pytest.raises(errors.ComponentError) as caught:
        registry.add(second())

    text = f"{second.__name__}: the name 'good' is taken by Wrong"
    assert str(caught.value).startswith(text + first.__name__)


def test_a_mistake_adds_nothing(registry) -> None:
    with pytest.raises(errors.ComponentError):
        registry.add(change(Good, label=""))

    registry.add(Good())


# States.


class Inner(models.Model, frozen=True, kw_only=True):
    number: int = 0


class Pair(NamedTuple):
    number: int


class Table(TypedDict):
    number: int


@dataclasses.dataclass
class Record:
    number: int


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        # Nobody would notice when one of their fields has a new name.
        (Inner, "'value' holds Inner, which cannot travel"),
        (tuple[Inner, ...], "'value' holds Inner"),
        (dict[str, Inner | None], "'value' holds Inner"),
        (
            Annotated[
                list[tuple[int, Inner]], msgspec.Meta(description="Few")
            ],
            "'value' holds Inner",
        ),
        (Pair, "'value' holds Pair"),
        (Table, "'value' holds Table"),
        (Record, "'value' holds Record"),
        # These could not come back as they were.
        (Any, "'value' holds Any"),
        (list, "'value' holds Any"),
        (object, "'value' holds object"),
        (complex, "'value' holds complex"),
        (models.Secret, "'value' holds Secret"),
        (models.Secret | None, "'value' holds Secret"),
        (models.Snowflake | int, "Snowflake | int` is not supported"),
        ("Missing", "'Missing' is not defined"),
    ],
)
def test_a_state_that_could_not_come_back_is_refused(
    registry, kind, expected
) -> None:
    state = msgspec.defstruct(
        "State", [("value", kind, None)], bases=(models.Model,), frozen=True
    )
    button = change(Good, state_type=state)

    with pytest.raises(errors.ComponentError) as added:
        registry.add(button)
    with pytest.raises(errors.ComponentError) as built:
        button.build(state())

    assert str(added.value).startswith("WrongGood: it cannot carry State. ")
    assert str(built.value).startswith("The button 'good' cannot carry State.")
    assert expected in str(added.value)
    assert expected in str(built.value)


# Functions.


def refuse(make: Callable[[], object], expected: str) -> None:
    with pytest.raises(errors.PhobosError, match=expected):
        make()


def test_a_button_function_that_phobos_could_not_call_is_refused() -> None:
    decorate = components.button("x", "Go", Target)

    async def another(
        context: interactions.Context, state: components.Empty
    ) -> None: ...

    async def nothing_fills_it(
        context: interactions.Context, state: Target, number: int
    ) -> None: ...

    async def too_few(context: interactions.Context) -> None: ...

    def not_async(context: interactions.Context, state: Target) -> None: ...

    wrong: list[tuple[Any, str]] = [
        (another, "another gets Target, but its parameter has the type Empt"),
        (nothing_fills_it, "nothing fills 'number'"),
        (too_few, "too_few"),
        (not_async, "async def"),
    ]
    for function, expected in wrong:
        refuse(lambda function=function: decorate(function), expected)


def test_the_advice_for_a_function_fits_a_function(registry) -> None:
    async def go(context: interactions.Context, state: Target) -> None: ...

    for button in (
        components.button("Roll again", "again", Target)(go),
        components.button("again", "", Target)(go),
    ):
        with pytest.raises(errors.ComponentError) as caught:
            registry.add(button)
        assert str(caught.value).startswith("go: ")
        assert "class" not in str(caught.value)


def test_a_form_function_must_take_every_answer() -> None:
    fields = {"reason": components.TextField("Why?")}
    decorate = components.form("x", "Go", Target, fields=fields)

    async def forgot(context: interactions.Context, state: Target) -> None: ...

    async def typo(
        context: interactions.Context, state: Target, reasn: str
    ) -> None: ...

    async def number(
        context: interactions.Context, state: Target, reason: int
    ) -> None: ...

    wrong: list[tuple[Any, str]] = [
        (forgot, "forgot: it needs a parameter 'reason'"),
        (typo, "Did you mean reasn"),
        (number, "'reason' gets str, but its type is int"),
    ]
    for function, expected in wrong:
        refuse(lambda function=function: decorate(function), expected)


@pytest.mark.parametrize(
    "decorate",
    [
        lambda **more: components.button("x", "Go", Target, **more),
        lambda **more: components.form("x", "Go", Target, fields={}, **more),
    ],
)
def test_a_setting_that_does_not_exist_is_refused(decorate) -> None:
    async def go(context: interactions.Context, state: Target) -> None: ...

    refuse(
        lambda: decorate(check=[1])(go),
        "go: there is no setting 'check'. Did you mean checks",
    )


def test_a_class_with_a_typing_mistake_is_refused() -> None:
    class Open(GoodMenu):
        check = (hooks.guild_only,)

    refuse(
        lambda: components.ComponentRegistry(NoCalls()).add(Open()),
        "Open: Phobos does not know 'check'. Did you mean checks",
    )


def test_a_registry_setting_that_does_not_exist_is_refused() -> None:
    wrong: Any = {"check": []}

    with pytest.raises(TypeError, match="check"):
        components.ComponentRegistry(NoCalls(), **wrong)


# Menus and fields.


def test_a_menu_says_where_its_choices_are_missing() -> None:
    class Open(GoodMenu):
        choices = ()

    class People(GoodMenu):
        choices = ()
        kind = components.MenuKind.USER

    empty = components.Empty()
    for make, expected in [
        (lambda: Open.build(empty), "It has no choices. Write them into the"),
        (lambda: Open.build(empty, choices=[]), "has no choices"),
        (lambda: GoodMenu.build(empty, choices=["c"]), "its choices already"),
        (lambda: People.build(empty, choices=["c"]), "remove its choices"),
        (lambda: Open.build(empty, choices="red"), "must be a list of texts"),
    ]:
        refuse(make, expected)


class Two(components.Menu[components.Empty]):
    """People must pick two. The choices come later."""

    name = "two"
    min_values = 2
    max_values = 2
    state_type = components.Empty

    @override
    async def pick(self, context, state, values) -> None: ...


def test_a_menu_that_gets_its_choices_later_can_want_several(
    registry,
) -> None:
    registry.add(Two())

    menu = Two.build(components.Empty(), choices=["a", "b", "c"])

    assert (menu.min_values, menu.max_values) == (2, 2)


@pytest.mark.parametrize(
    ("least", "most", "expected"),
    [
        (3, 2, "menu picks: 3 to 2, but the most is 25"),
        (26, 26, "menu picks: 26 to 25, but the most is 25"),
        (0, 0, "menu picks: 0 to 0, but the most is 25"),
    ],
)
def test_wrong_numbers_are_loud_without_choices_too(
    registry, least, most, expected
) -> None:
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(change(Two, min_values=least, max_values=most))


def test_a_menu_with_too_few_choices_says_so(registry) -> None:
    expected = "People must pick at least 2, but it offers only 1. Give it"

    refuse(lambda: Two.build(components.Empty(), choices=["a"]), expected)
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(change(Two, choices=["a"]))


@pytest.mark.parametrize(
    ("make", "expected"),
    [
        (lambda: components.TextField(""), "The label is empty"),
        (lambda: components.TextField("x" * 46), "The label has 46"),
        (lambda: components.TextField("x", "x" * 101), "description has 101"),
        (
            lambda: components.TextField("x", placeholder="x" * 101),
            "The placeholder has 101",
        ),
        (lambda: components.TextField("x", max_length=4001), "0 to 4001"),
        (lambda: components.TextField("x", max_length=0), "0 to 0"),
        (
            lambda: components.TextField("x", min_length=3, max_length=2),
            "3 to 2",
        ),
        (lambda: components.TextField("x", min_length=-1), "-1 to 4000"),
        (lambda: components.ChoiceField("x", choices=[]), "options: it can"),
        (
            lambda: components.ChoiceField("x", choices=["a", "a"]),
            "the same value",
        ),
        (
            lambda: components.ChoiceField(
                "x", choices=[str(n) for n in range(26)]
            ),
            "options: 26, the limit is 25",
        ),
        (lambda: components.FileField("x", max_files=0), "max_files is 0"),
        (lambda: components.FileField("x", max_files=11), "max_files is 11"),
        (
            lambda: components.FileField(
                "x", file_types=[f".{n}" for n in range(11)]
            ),
            "a list of up to 10",
        ),
        (lambda: components.FileField("x", file_types="image"), "a list of"),
        *(
            (
                lambda kind=kind: components.FileField("x", file_types=[kind]),
                f"'{kind}' is no type of file. Write image, video, audio or",
            )
            for kind in ("png", "images", "Image", "image/png", "", ".")
        ),
        (
            lambda: components.FileField("x", file_types=["." + "a" * 16]),
            "up to 16 characters",
        ),
        (
            lambda: components.FileField("x", file_types=[".pdf", ".PDF"]),
            "the same one twice",
        ),
        *(
            (
                lambda wrong=wrong: components.ChoiceField("x", choices=wrong),
                "choices must be a list of texts",
            )
            for wrong in ("red", [1, 2], {"Red": 1}, 5)
        ),
    ],
)
def test_a_field_that_discord_would_refuse_raises_at_once(
    make, expected
) -> None:
    with pytest.raises(ValueError, match=expected):
        make()


def test_the_largest_fields_are_fine() -> None:
    components.TextField(
        "x" * 45,
        "x" * 100,
        placeholder="x" * 100,
        min_length=4000,
        max_length=4000,
    )
    endings = [f".{number}{'a' * 14}" for number in range(7)]
    components.FileField(
        "x", max_files=10, file_types=["image", "video", "audio", *endings]
    )
    components.ChoiceField("x", choices=[str(n) for n in range(25)])
