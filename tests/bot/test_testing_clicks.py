"""A test can click, pick and send a form, as a person would."""

from collections.abc import Sequence
from typing import Any, override

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful
from phobos import shared
from phobos import testing

Context = interactions.Context
P = permissions.Permissions
STRANGER = "This is not for you."
BEN = models.User(id=models.Snowflake(5), username="ben")


class Coins:
    """What the bot shares."""

    paid = 0


class Order(models.Model, frozen=True, kw_only=True):
    coins: int


@components.button("pay", "Pay", Order, needs=P.MANAGE_GUILD)
async def pay(
    context: Context, state: Order, bank: shared.Shared[Coins]
) -> None:
    bank.paid += state.coins
    await context.update(f"You have paid {state.coins} coins.")


class Pay(components.Button[Order]):
    name = "pay-class"
    label = "Pay"
    state_type = Order
    needs = P.MANAGE_GUILD

    def __init__(self, bank: Coins) -> None:
        self.bank = bank

    @override
    async def click(self, context: Context, state: Order) -> None:
        self.bank.paid += state.coins
        await context.update(f"You have paid {state.coins} coins.")


@components.button("yes", "Yes", checks=[hooks.Cooldown(1, seconds=60)])
async def agree(context: Context) -> None:
    await context.respond("Yes!", private=True)


def show(answers: list[testing.Answer]) -> list[tuple[str, bool]]:
    return [(answer.content, answer.is_private) for answer in answers]


@pytest.mark.parametrize("kind", ["function", "class"])
async def test_a_click_runs_everything_of_a_button(kind) -> None:
    bank = Coins()
    button = pay if kind == "function" else Pay(bank)
    boss = testing.FakeContext(allowed=P.MANAGE_GUILD, shared={Coins: bank})
    other = testing.FakeContext(shared={Coins: bank})

    allowed = await testing.click(button, boss, Order(coins=5))
    refused = await testing.click(button, other, Order(coins=7))

    assert show(allowed) == [("You have paid 5 coins.", False)]
    assert show(refused) == [
        ("You need these permissions: Manage Server.", True)
    ]
    assert bank.paid == 5


async def test_a_button_can_belong_to_one_person() -> None:
    ada, bob = testing.FakeContext(), testing.FakeContext()

    assert ada.member is not None
    for owner in (ada.user, ada.member, ada.user.id):
        first = await testing.click(agree, bob, only_for=owner)
        assert show(first) == [(STRANGER, True)]
    # The refusals above have not used up the cooldown.
    assert show(await testing.click(agree, ada, only_for=ada.user)) == [
        ("Yes!", True)
    ]
    (second,) = await testing.click(agree, ada, only_for=ada.user)
    assert "Try again" in second.content
    assert show(await testing.click(agree)) == [("Yes!", True)]


async def test_a_click_is_about_the_message_with_the_button() -> None:
    seen: list[models.Message] = []

    @components.button("next", "Next")
    async def go_on(context: Context) -> None:
        assert context.message is not None
        seen.append(context.message)
        await context.update("Two")
        await context.respond("Done")

    old = models.Message(
        id=models.Snowflake(8),
        channel_id=models.Snowflake(3),
        author=BEN,
        content="One",
    )
    context = testing.FakeContext(message=old)

    given = await testing.click(go_on, context)
    fresh = await testing.click(go_on)

    assert [answer.content for answer in given] == ["Two", "Done"]
    assert [answer.content for answer in fresh] == ["Two", "Done"]
    first, second = seen
    assert (first.id, first.content) == (8, "One")
    for message in seen:
        (row,) = message.components
        assert isinstance(row, models.ActionRow)
        assert row.components == (go_on.build(),)
    # The message can act, as any other thing in a test.
    await first.delete()
    assert [call.name for call in context.rest.calls] == ["delete_message"]
    await second.delete()
    # Afterwards, the context is as it was.
    assert context.message == old
    assert second.author.bot


async def test_a_message_that_has_the_button_keeps_its_look() -> None:
    row = layouts.row(agree.build(), models.Button(label="B", custom_id="b"))
    context = testing.FakeContext()
    # As in a test for 0.0.3, which could only write to it.
    context.message = models.Message(
        id=models.Snowflake(8),
        channel_id=models.Snowflake(3),
        author=BEN,
        components=(row,),
    )
    seen: list[models.Message | None] = []

    @components.button("yes", "Yes")
    async def look(context: Context) -> None:
        seen.append(context.message)
        await context.delete()

    (answer,) = await testing.click(look, context)

    assert answer.is_deleted
    assert seen[0] is not None
    assert seen[0].components == (row,)
    assert context.message == seen[0]


# Menus.


@components.menu("color", choices={"Red": "r", "Blue": "b"}, max_values=2)
async def pick_color(context: Context, picked: list[str]) -> None:
    await context.respond(" ".join(picked))


@components.menu("winner")
async def pick_winner(context: Context, picked: Sequence[models.User]) -> None:
    await context.update(f"{picked[0]} wins!")


class Anybody(components.Menu[components.Empty]):
    name = "anybody"
    kind = components.MenuKind.MENTIONABLE
    max_values = 3

    @override
    async def pick(self, context, state, values) -> None:
        users = [user.username for user in self.users]
        roles = [role.name for role in self.roles]
        await context.respond(f"{users} {roles} {values}")


@components.menu("place", channel_types=[models.ChannelType.GUILD_TEXT])
async def pick_place(
    context: Context, picked: Sequence[models.Channel]
) -> None:
    await context.respond(picked[0].name or "")


@components.menu("list", state_type=Order)
async def pick_line(context: Context, state: Order, picked: list[str]) -> None:
    await context.respond(f"{picked[0]} for {state.coins}")


async def test_every_kind_of_menu_can_be_used() -> None:
    role = models.Role(id=models.Snowflake(6), name="Red")
    member = models.Member(user=models.User(id=7, username="ada"))
    here = models.Channel(
        id=models.Snowflake(9), type=models.ChannelType.GUILD_TEXT, name="hi"
    )

    colors = await testing.pick(pick_color, picked=["r", "b"])
    winner = await testing.pick(pick_winner, picked=[BEN])
    second = await testing.pick(pick_winner, picked=[member])
    anybody = await testing.pick(Anybody(), picked=[member, role])
    place = await testing.pick(pick_place, picked=[here])
    line = await testing.pick(
        pick_line, None, Order(coins=3), picked=["cat"], choices=["cat", "dog"]
    )

    assert [
        answer.content
        for answer in (*colors, *winner, *second, *anybody, *place, *line)
    ] == [
        "r b",
        "<@5> wins!",
        "<@7> wins!",
        "['ada'] ['Red'] ['7', '6']",
        "hi",
        "cat for 3",
    ]


async def test_only_the_owner_can_pick() -> None:
    ada, bob = testing.FakeContext(), testing.FakeContext()

    first = await testing.pick(
        pick_color, bob, picked=["r"], only_for=ada.user
    )
    second = await testing.pick(
        pick_color, ada, picked=["r"], only_for=ada.user
    )

    assert show(first) == [(STRANGER, True)]
    assert show(second) == [("r", False)]


@pytest.mark.parametrize(
    ("menu", "picked", "problem"),
    [
        (pick_color, [], "somebody picks 1 to 2 in the menu 'color', not 0."),
        (
            pick_color,
            ["r", "b", "r"],
            "somebody picks 1 to 2 in the menu 'color', not 3.",
        ),
        (
            pick_color,
            ["Red"],
            "the menu 'color' does not offer this. Use what the bot gets, "
            "such as 'r', and not what people read.",
        ),
        (
            pick_winner,
            ["5"],
            "the menu 'winner' does not offer this. Discord fills it, so "
            "give the objects, such as models.User(id=...).",
        ),
        (
            pick_winner,
            [models.Role(id=models.Snowflake(6))],
            "the menu 'winner' does not offer this. Discord fills it, so "
            "give the objects, such as models.User(id=...).",
        ),
    ],
)
async def test_nobody_can_pick_what_is_not_there(
    menu, picked, problem
) -> None:
    with pytest.raises(errors.BadValueError) as caught:
        await testing.pick(menu, picked=picked)

    assert str(caught.value) == f"In Discord, {problem}"


# Forms.


@components.form(
    "report",
    "Report",
    Order,
    fields={
        "text": components.TextField("What?", min_length=3),
        "kind": components.ChoiceField("Kind", choices={"Bug": "b"}),
        "loud": components.CheckField("Loud?", checked=True),
        "files": components.FileField("Files", required=False),
    },
    ephemeral=True,
)
async def report(
    context: Context,
    state: Order,
    text: str,
    kind: str,
    *,
    loud: bool,
    files: list[models.Attachment],
) -> None:
    names = [file.filename for file in files]
    await context.respond(f"{state.coins} {text} {kind} {loud} {names}")


class Why(components.Form[components.Empty]):
    name = "why"
    title = "Why?"
    why = components.TextField("Why?")

    @override
    async def submit(self, context: Context, state: components.Empty) -> None:
        await context.respond(self.why)


async def test_a_form_gets_what_somebody_has_entered() -> None:
    file = models.Attachment(id=models.Snowflake(4), filename="a.txt")

    whole = await testing.submit(
        report,
        None,
        Order(coins=2),
        text="Broken",
        kind="b",
        loud=False,
        files=[file],
    )
    # What nobody touches stays as it is.
    short = await testing.submit(
        report, None, Order(coins=2), text="Broken", kind="b"
    )
    form = Why()
    alone = await testing.submit(form, why="So")

    assert show(whole) == [("2 Broken b False ['a.txt']", True)]
    assert show(short) == [("2 Broken b True []", True)]
    assert show(alone) == [("So", False)]
    # Only a copy for this use knows the answer.
    with pytest.raises(errors.NoValueError):
        assert form.why


async def test_a_form_refuses_as_in_discord() -> None:
    short = await testing.submit(
        report, None, Order(coins=2), text="Hi", kind="b"
    )
    empty = await testing.submit(Why())

    assert show(short) == [('"What?" needs 3 to 4000 characters.', True)]
    assert show(empty) == [('"Why?" needs an answer.', True)]
    with pytest.raises(errors.BadValueError) as caught:
        await testing.submit(Why(), whi="So")
    assert str(caught.value) == ("The form 'why' has no field 'whi'.")


class MemberField(components.Field[str], frozen=True, kw_only=True):
    """A field of somebody's own, for a person in the server."""

    answer_type = str

    @override
    def draw(self, name: str) -> models.Component:
        return models.UserSelect(custom_id=name)

    @override
    def read(self, part: models.FormPart, found: models.Resolved) -> str:
        (key,) = part.values
        return found.members[models.Snowflake(key)].display_name


async def test_a_form_can_have_a_field_of_your_own() -> None:
    @components.form("who", "Who?", fields={"who": MemberField("Who?")})
    async def choose(context: Context, who: str) -> None:
        await context.respond(who)

    member = models.Member(user=BEN, nick="Benny")

    (answer,) = await testing.submit(choose, who=member)

    assert answer.content == "Benny"


async def test_a_form_can_have_a_field_with_any_name() -> None:
    names = ("form", "context", "state")
    fields = {name: components.TextField(name) for name in names}

    @components.form("odd", "Odd", fields=fields)
    async def odd(it: Context, *, form: str, context: str, state: str) -> None:
        await it.respond(form + context + state)

    filled: Any = {"form": "a", "context": "b", "state": "c"}
    (answer,) = await testing.submit(odd, **filled)

    assert answer.content == "abc"


# From one to the next.


async def test_a_command_leads_to_a_button_and_that_one_to_a_form() -> None:
    @components.button("write", "Write")
    async def write(context: Context) -> None:
        await context.open_form(Why.build())

    @commands.command()
    async def start(context: Context) -> None:
        """Start."""
        await context.respond("Go!", components=[write.build()])

    ada = testing.FakeContext()

    (first,) = await testing.run(start, ada)
    (row,) = first.message.components
    assert row == layouts.row(write.build())
    assert await testing.click(write, ada) == []
    assert ada.form == Why.build()
    (last,) = await testing.submit(Why(), ada, why="So")
    assert last.content == "So"
    assert ada.form is None


# Mistakes.


async def test_an_error_comes_out_of_the_test() -> None:
    @components.button("bad", "Bad")
    async def bad(context: Context) -> None:
        raise ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        await testing.click(bad)

    caught: list[Exception] = []

    @bad.handles_errors
    async def explain(context: Context, error: Exception) -> None:
        caught.append(error)
        await context.respond("Sorry")

    assert show(await testing.click(bad)) == [("Sorry", False)]
    assert len(caught) == 1


async def test_a_missing_shared_value_is_explained() -> None:
    with pytest.raises(errors.NotSharedError) as caught:
        await testing.click(pay, None, Order(coins=1))

    assert "The button 'pay' wants 'bank', but no Coins" in str(caught.value)
    assert "testing.FakeContext(shared={...})" in str(caught.value)


async def test_a_button_can_use_the_client_of_the_bot() -> None:
    @components.button("clean", "Clean")
    async def clean(
        context: Context, rest: shared.Shared[restful.RESTClient]
    ) -> None:
        await rest.delete_message(3, 4)

    context = testing.FakeContext()

    await testing.click(clean, context)

    assert context.rest.calls == [
        testing.Call(name="delete_message", arguments=(3, 4))
    ]


@pytest.mark.parametrize(
    ("use", "wrong", "problem"),
    [
        (testing.click, Pay, "a button as an object, such as Yes()"),
        (testing.click, pick_color, "a button as an object, such as Yes()"),
        (testing.click, agree.build(), "a button as an object"),
        (testing.submit, Why, "a form as an object, such as Note()"),
        (
            lambda menu: testing.pick(menu, picked=[]),
            agree,
            "a menu as an object, such as Color()",
        ),
    ],
)
async def test_each_takes_only_its_own_kind(use, wrong, problem) -> None:
    with pytest.raises(errors.ComponentError) as caught:
        await use(wrong)

    assert problem in str(caught.value)


async def test_a_button_that_the_bot_would_refuse_is_refused() -> None:
    class Wrong(components.Button[components.Empty]):
        name = "wrong"
        label = "Wrong"
        only_for = 5

        @override
        async def click(self, context, state) -> None: ...

    with pytest.raises(errors.ComponentError, match="does not read only_for"):
        await testing.click(Wrong())
    with pytest.raises(errors.ComponentError, match="carries a state"):
        await testing.click(pay, testing.FakeContext(shared={Coins: Coins()}))
