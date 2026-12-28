"""Menus as functions, and what their choices and channels can be."""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, override

import pytest

from interactions import clicks
from phobos import components
from phobos import errors
from phobos import interactions
from phobos import models
from phobos import shared

Context = interactions.Context
TARGET = clicks.TARGET
OLD = ("This menu is out of date.", True)

EVE = {"id": "70", "username": "eve"}
DAN = {"id": "71", "username": "dan"}
ADMIN = {"id": "80", "name": "Admin"}
GENERAL = {"id": "90", "type": 0, "name": "general", "permissions": "0"}
LOBBY = {"id": "91", "type": 2, "name": "lobby", "permissions": "0"}


@components.menu("color", "Pick a color", choices={"Red": "r", "Blue": "b"})
async def color(context: Context, picked: Sequence[str]) -> None:
    await context.respond(f"text {picked}")


@components.menu("users", max_values=2)
async def users(context: Context, picked: Sequence[models.User]) -> None:
    await context.respond(f"users {[user.username for user in picked]}")


@components.menu("roles", max_values=2)
async def roles(context: Context, picked: Sequence[models.Role]) -> None:
    await context.respond(f"roles {[role.name for role in picked]}")


@components.menu("channels", max_values=2)
async def channels(context: Context, picked: Sequence[models.Channel]) -> None:
    await context.respond(f"channels {[channel.name for channel in picked]}")


# What the function gets.


@pytest.mark.parametrize(
    "case",
    [
        (color, ["Blue"], "text ['b']"),
        (users, [DAN, EVE], "users ['dan', 'eve']"),
        (roles, [ADMIN], "roles ['Admin']"),
        (channels, [LOBBY, GENERAL], "channels ['lobby', 'general']"),
    ],
)
async def test_the_type_of_the_list_says_what_people_pick(
    discord, rest, registry, ada, case
) -> None:
    menu, picked, expected = case
    registry.add(menu)
    message = await clicks.post(discord, rest, menu.build())
    await clicks.pick(registry, ada, message, *picked)

    assert clicks.shown(discord) == [(expected, False)]


async def test_the_state_comes_before_the_list(discord, rest, ada) -> None:
    @components.menu("a", "Who?", clicks.Target)
    async def with_state(
        context: Context,
        state: clicks.Target,
        picked: Sequence[models.User],
        text: shared.Shared[str],
    ) -> None:
        await context.respond(f"{state.user_id} {picked[0].username} {text}")

    @components.menu("b", "What?", choices=["x"])
    async def without(
        context: Context, picked: Sequence[str], text: shared.Shared[str]
    ) -> None:
        await context.respond(f"{picked[0]} {text}")

    values = shared.Values()
    registry = components.ComponentRegistry(rest, shared=values)
    registry.add(with_state)
    registry.add(without)
    assert len(registry.list_missing()) == 2
    values.put(str, "five")

    message = await clicks.post(discord, rest, with_state.build(TARGET))
    await clicks.pick(registry, ada, message, EVE)
    message = await clicks.post(discord, rest, without.build())
    await clicks.pick(registry, ada, message, "x")

    assert clicks.shown(discord) == [("7 eve five", False), ("x five", False)]


async def test_the_decorator_says_how_many(
    discord, rest, registry, ada
) -> None:
    @components.menu(
        "many", "Pick", choices=["a", "b", "c"], min_values=0, max_values=2
    )
    async def many(context: Context, picked: Iterable[str]) -> None:
        await context.respond(f"{[*picked]}")

    registry.add(many)
    menu = many.build()
    assert (menu.placeholder, menu.min_values, menu.max_values) == (
        "Pick",
        0,
        2,
    )
    message = await clicks.post(discord, rest, menu)
    for picked in ([], ["c", "a"]):
        await clicks.pick(registry, ada, message, *picked)
    raw = ada.pick(message, "a")
    raw["data"]["values"] = ["a", "b", "c"]
    await registry.handle(clicks.read(raw))

    assert clicks.shown(discord) == [
        ("[]", False),
        ("['c', 'a']", False),
        OLD,
    ]


async def test_choices_can_come_when_the_menu_is_built(
    discord, rest, registry, ada
) -> None:
    @components.menu("song", max_values=5)
    async def song(context: Context, picked: Sequence[str]) -> None:
        await context.respond(" ".join(picked))

    registry.add(song)
    with pytest.raises(errors.ComponentError, match="It has no choices"):
        song.build()
    menu = song.build(choices={"One": "1", "Two": "2"})
    message = await clicks.post(discord, rest, menu)
    await clicks.pick(registry, ada, message, "Two", "One")
    raw = ada.pick(message, "One")
    raw["data"]["values"] = ["3"]
    await registry.handle(clicks.read(raw))

    assert clicks.shown(discord) == [("2 1", False), OLD]


async def test_what_a_function_menu_does_not_offer_is_out_of_date(
    discord, rest, registry, ada
) -> None:
    registry.add(color)
    message = await clicks.post(discord, rest, color.build())
    raw = ada.pick(message, "Red")
    raw["data"]["values"] = ["Red"]
    await registry.handle(clicks.read(raw))

    assert clicks.shown(discord) == [OLD]


# Functions that no menu can call.


def test_a_function_must_say_what_it_wants() -> None:
    async def bare(context, picked) -> None: ...

    async def nothing(context: Context) -> None: ...

    async def one(context: Context, picked: str) -> None: ...

    async def numbers(context: Context, picked: Sequence[int]) -> None: ...

    async def members(
        context: Context, picked: Sequence[models.Member]
    ) -> None: ...

    async def open_list(context: Context, picked: Sequence) -> None: ...

    async def pairs(context: Context, picked: Mapping[str, str]) -> None: ...

    async def state(context: Context, state: clicks.Target) -> None: ...

    async def late(
        context: Context, picked: Sequence[str], state: clicks.Target
    ) -> None: ...

    decorate: Any = components.menu("x", choices=["a"])
    for function in (bare, nothing, one, numbers, members, open_list, pairs):
        with pytest.raises(errors.SignatureError) as caught:
            decorate(function)
        assert str(caught.value) == (
            f"{function.__name__}: a menu gives a list of what somebody "
            "picked. Write picked: list[str] after the context, or "
            "models.User, models.Role or models.Channel in the place of str."
        )

    async def fixed(context: Context, picked: set[str]) -> None: ...

    with pytest.raises(errors.SignatureError, match="gets list, but its"):
        decorate(fixed)
    for function in (state, late):
        with pytest.raises(errors.SignatureError, match="names none"):
            decorate(function)


def test_a_function_must_take_the_state_that_the_decorator_names() -> None:
    async def forgot(context: Context, picked: Sequence[str]) -> None: ...

    async def swapped(
        context: Context, picked: Sequence[str], state: clicks.Target
    ) -> None: ...

    async def another(
        context: Context, state: components.Empty, picked: Sequence[str]
    ) -> None: ...

    decorate: Any = components.menu("x", "X", clicks.Target, choices=["a"])
    for function, expected in [
        (forgot, "Write picked: list[str] after the context and the st"),
        (swapped, "Write picked: list[str] after the context and the st"),
        (another, "another gets Target, but its parameter has the type Em"),
    ]:
        with pytest.raises(errors.SignatureError) as caught:
            decorate(function)
        assert expected in str(caught.value)


def test_a_setting_of_a_menu_with_a_typing_mistake_is_refused() -> None:
    wrong: Any = {"channel_type": [models.ChannelType.GUILD_TEXT]}
    decorate: Any = components.menu("x", **wrong)

    async def pick(context: Context, picked: Sequence[str]) -> None: ...

    with pytest.raises(errors.PhobosError, match="there is no setting 'chan"):
        decorate(pick)


# Channels.

TEXT = (models.ChannelType.GUILD_TEXT,)


@components.menu("where", channel_types=TEXT)
async def where(context: Context, picked: Sequence[models.Channel]) -> None:
    await context.respond(f"in {picked[0].name}")


class Where(components.Menu[components.Empty]):
    name = "where"
    kind = components.MenuKind.CHANNEL
    channel_types = TEXT

    @override
    async def pick(
        self,
        context: Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.respond(f"in {self.channels[0].name}")


@pytest.mark.parametrize("menu", [where, Where()])
async def test_a_menu_offers_only_some_channels(
    discord, rest, registry, ada, menu
) -> None:
    registry.add(menu)
    made = menu.build()
    assert isinstance(made, models.ChannelSelect)
    assert made.channel_types == TEXT
    message = await clicks.post(discord, rest, made)
    assert message["components"][0]["components"][0]["channel_types"] == [0]

    await clicks.pick(registry, ada, message, GENERAL)
    # Nobody can pick this in the app, but somebody can write it.
    await clicks.pick(registry, ada, message, LOBBY)

    assert clicks.shown(discord) == [("in general", False), OLD]


def test_channel_types_that_make_no_sense_are_refused(registry) -> None:
    class People(Where):
        kind = components.MenuKind.USER

    class Texts(Where):
        kind = components.MenuKind.TEXT
        choices = ("a",)

    class Numbers(Where):
        channel_types: Any = (0,)

    class NoList(Where):
        channel_types: Any = models.ChannelType.GUILD_TEXT

    decorate: Any = components.menu("x", channel_types=TEXT, choices=["a"])

    @decorate
    async def picks_text(context: Context, picked: Sequence[str]) -> None: ...

    only = "Only a menu for channels can have channel_types."
    must = "channel_types must be a list, such as [models.ChannelType.GUILD_T"
    for menu, expected in [
        (People(), only),
        (Texts(), only),
        (picks_text, only),
        (Numbers(), must),
        (NoList(), must),
    ]:
        with pytest.raises(errors.ComponentError) as added:
            registry.add(menu)
        with pytest.raises(errors.ComponentError) as built:
            menu.build()
        assert expected in str(added.value)
        assert expected in str(built.value)


# Choices with more than a text.

TEA = models.SelectOption(
    label="Tea",
    value="t",
    description="Hot",
    emoji=models.PartialEmoji(name="\N{HOT BEVERAGE}"),
)
MILK = models.SelectOption(label="Milk", value="m", default=True)


async def test_choices_can_be_whole_options(
    discord, rest, registry, ada
) -> None:
    @components.menu("drink", choices=[TEA, "Water"])
    async def drink(context: Context, picked: Sequence[str]) -> None:
        await context.respond(picked[0])

    class Drink(components.Menu[components.Empty]):
        name = "drink-2"

        @override
        async def pick(
            self,
            context: Context,
            state: components.Empty,
            values: Sequence[str],
        ) -> None:
            await context.respond(values[0])

    registry.add(drink)
    registry.add(Drink())
    first = drink.build()
    second = Drink.build(choices=[TEA, MILK])

    water = models.SelectOption(label="Water", value="Water")
    assert isinstance(first, models.StringSelect)
    assert isinstance(second, models.StringSelect)
    assert (first.options, second.options) == ((TEA, water), (TEA, MILK))
    for menu in (first, second):
        message = await clicks.post(discord, rest, menu)
        await clicks.pick(registry, ada, message, "Tea")
    assert clicks.shown(discord) == [("t", False)] * 2


def test_no_more_choices_can_be_picked_from_the_start_than_allowed(
    registry,
) -> None:
    another = models.SelectOption(label="Juice", value="j", default=True)

    @components.menu("one", choices=[MILK, another])
    async def one(context: Context, picked: Sequence[str]) -> None: ...

    @components.menu("two", choices=[MILK, another], max_values=2)
    async def two(context: Context, picked: Sequence[str]) -> None: ...

    expected = "2 choices are picked from the start, but people can pick only"
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(one)
    with pytest.raises(errors.ComponentError, match=expected):
        one.build()
    with pytest.raises(ValueError, match=expected):
        components.ChoiceField("Which?", choices=[MILK, another])
    registry.add(two)


@pytest.mark.parametrize(
    "wrong",
    [
        "red",
        ["red", 5],
        {"red": 5},
        {5: "red"},
        [("Red", "r")],
        5,
        [components.MenuKind.TEXT],
    ],
)
def test_wrong_choices_say_what_to_write(registry, wrong) -> None:
    @components.menu("x", choices=wrong)
    async def pick(context: Context, picked: Sequence[str]) -> None: ...

    @components.menu("y")
    async def later(context: Context, picked: Sequence[str]) -> None: ...

    expected = "choices must be a list of texts, or a dict such as"
    with pytest.raises(errors.ComponentError, match=expected):
        registry.add(pick)
    with pytest.raises(errors.ComponentError, match=expected):
        later.build(choices=wrong)
    with pytest.raises(ValueError, match=expected):
        components.ChoiceField("Which?", choices=wrong)


@pytest.mark.parametrize(
    ("name", "advice"),
    [
        ("options", "Write choices."),
        ("disabled", "Remove it"),
        ("default_values", "Remove it"),
        ("required", "Remove it"),
    ],
)
def test_a_menu_refuses_a_name_that_it_does_not_read(
    registry, name, advice
) -> None:
    wrong = type("Wrong", (Where,), {name: ()})

    with pytest.raises(errors.ComponentError) as caught:
        registry.add(wrong())
    assert f"does not read {name!r}" in str(caught.value)
    assert advice in str(caught.value)


@pytest.mark.parametrize("kind", [list[str], Sequence[str], Iterable[str]])
async def test_every_type_for_a_list_gets_a_list(
    discord, rest, registry, ada, kind
) -> None:
    got = []

    async def take(context: Context, picked: kind) -> None:
        got.append(picked)

    menu = components.menu("x", choices=["a", "b"], max_values=2)(take)
    registry.add(menu)
    message = await clicks.post(discord, rest, menu.build())
    await clicks.pick(registry, ada, message, "a", "b")

    assert got == [["a", "b"]]


async def test_people_come_in_a_list_too(discord, rest, registry, ada) -> None:
    got = []

    @components.menu("x")
    async def take(context: Context, picked: list[models.User]) -> None:
        got.append(picked)

    registry.add(take)
    message = await clicks.post(discord, rest, take.build())
    await clicks.pick(registry, ada, message, ada.user)

    assert [type(each) for each in got] == [list]
    assert [each.id for each in got[0]] == [ada.id]
