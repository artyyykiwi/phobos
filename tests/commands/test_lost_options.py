"""An option in the wrong place is an error, and not simply gone."""

import dataclasses
import datetime
import functools
import re
import typing
from typing import Annotated, Any, ClassVar, Literal, override

import msgspec
import pytest

from phobos import commands
from phobos import errors
from phobos import interactions
from phobos import models
from phobos import shared
from phobos import signatures
from phobos import testing

if typing.TYPE_CHECKING:
    # Python never runs this line, so the name does not exist.
    from phobos import intents as only_for_types

type Size = Literal["small", "large"]
type Whom = Annotated[models.Member, "Whom"]
UNDERSCORE = "begin its name with an underscore."


@dataclasses.dataclass(frozen=True)
class AtLeast:
    """What many other tools put into `Annotated`."""

    ge: int


def make(
    values: dict[str, Any] | None = None,
    hints: dict[str, Any] | None = None,
    parent: type[commands.Command] = commands.Command,
) -> commands.Command:
    """Builds a command from what somebody writes into its class."""

    async def run(self, context: interactions.Context) -> None: ...

    kind = type(
        "Ban",
        (parent,),
        {
            "name": "ban",
            "description": "Ban somebody",
            "run": run,
            "__module__": __name__,
            **(values or {}),
        },
    )
    kind.__annotations__ = hints or {}
    return kind()


def add(command: commands.Command) -> commands.CommandRegistry:
    registry = commands.CommandRegistry(testing.FakeRESTClient())
    registry.add(command)
    return registry


# A type in the place of an option.


@pytest.mark.parametrize(
    ("value", "advice"),
    [
        (models.Member, 'commands.member("...")'),
        (models.User, 'commands.whole_user("...")'),
        (models.Channel, 'commands.whole_channel("...")'),
        (models.Role, 'commands.whole_role("...")'),
        (models.Attachment, 'commands.attachment("...")'),
        (commands.UserId, 'commands.user("...")'),
        (commands.ChannelId, 'commands.channel("...")'),
        (commands.RoleId, 'commands.role("...")'),
        (str, 'commands.string("...")'),
        (int, 'commands.integer("...")'),
        (float, 'commands.number("...")'),
        (bool, 'commands.boolean("...")'),
        (datetime.timedelta, 'commands.duration("...")'),
        (Size, 'commands.string("...", choices=["small", "large"])'),
        (Literal[1, 2], 'commands.integer("...", choices=[1, 2])'),
        (Whom, 'commands.member("Whom")'),
        (Annotated[int, "How many"], 'commands.integer("How many")'),
        (models.Member | None, 'commands.member("...", default=None)'),
    ],
)
def test_a_type_as_a_value_is_no_option(value, advice) -> None:
    with pytest.raises(errors.CommandError) as caught:
        add(make({"who": value}))
    assert str(caught.value) == (
        f"Ban: 'who' is a type and no option. Write who = {advice}. If your "
        f"own code reads it, {UNDERSCORE}"
    )


def test_a_function_without_its_brackets_is_no_option() -> None:
    for value, hints in ((commands.member, {}), (None, commands.member)):
        command = make({"who": value}) if value else make(hints={"who": hints})
        with pytest.raises(errors.CommandError) as caught:
            add(command)
        assert 'Write who = commands.member("...").' in str(caught.value)


@pytest.mark.parametrize(
    ("hint", "values", "advice"),
    [
        (models.Member, {}, 'commands.member("...")'),
        (models.User | None, {}, 'commands.whole_user("...", default=None)'),
        (commands.RoleId, {}, 'commands.role("...")'),
        (Whom, {}, 'commands.member("Whom")'),
        ("models.Member", {}, 'commands.member("...")'),
        ('Annotated[models.Member, "Whom"]', {}, 'commands.member("Whom")'),
        (
            Annotated[int, 'How "many"'],
            {"who": 6},
            'commands.integer("How \\"many\\"", default=6)',
        ),
        (Annotated[Size, "How"], {}, 'commands.string("How", choices=['),
        (
            Annotated[models.Member, commands.member("Whom")],
            {},
            'commands.member("Whom")',
        ),
        (
            Annotated[int, commands.integer("How many")],
            {"who": 6},
            'commands.integer("How many", default=6)',
        ),
        (
            Annotated[int, commands.integer("How many", min_value=2)],
            {},
            'commands.integer("How many", min_value=2)',
        ),
        (commands.member("Whom"), {}, 'commands.member("Whom")'),
    ],
)
def test_an_annotation_is_no_option(hint, values, advice) -> None:
    with pytest.raises(errors.CommandError) as caught:
        add(make(values, {"who": hint}))
    text = (
        "Ban: 'who' has only a type, and in a class this makes no option. "
        f"Write who = {advice}"
    )
    assert str(caught.value).startswith(text)
    assert str(caught.value).endswith(UNDERSCORE)


def test_it_also_finds_them_in_a_class_between() -> None:
    parent: Any = type(make({"who": models.Member}))
    child: Any = type(make(hints={"where": models.Channel}))

    for command, name in (
        (make(parent=parent), "who"),
        (make(parent=child), "where"),
    ):
        with pytest.raises(errors.CommandError, match=f"Ban: '{name}' "):
            add(command)
    # Whoever repairs it below has repaired it.
    add(make({"who": commands.member("Whom")}, parent=parent))


class Everything(commands.Command):
    """Attributes that are fine, and what people do with them."""

    name = "everything"
    description = "Use a lot of attributes"

    who = commands.member("Whom")
    sides: int = commands.integer("How many", default=6)
    _kind = models.Member
    _hidden: models.Member
    color = 0xFF0000
    seconds = 30
    limit: int = 5
    counts: dict[str, int]
    coins: int
    text: str
    owner: models.User
    last: models.Member | None
    channel: Annotated[models.Channel, "Where it began"]
    parent: models.Role
    log: shared.Shared[models.Message]
    ALL: ClassVar[list[type]] = [int, str]
    number: ClassVar[int] = 4
    unknown: "only_for_types.Intents"
    unknown_text: "Annotated[only_for_types.Intents, 'Text']"
    error = errors.CommandError
    made = functools.partial(int, base=2)

    def __init__(self) -> None:
        super().__init__()
        self.owner = models.User(id=models.Snowflake(1))

    def _open(self) -> None:
        def later() -> None:
            self.last = None

        later()

    @functools.cache  # noqa: B019 (it is only for this test)
    def _note(self, role: models.Role) -> None:
        self.parent = role

    @property
    def place(self) -> models.Channel:
        self.channel = models.Channel(id=models.Snowflake(5), type=0)
        return self.channel

    @override
    async def run(self, context: interactions.Context) -> None: ...


def test_an_attribute_of_your_own_is_fine() -> None:
    command = Everything()

    registry = add(command)

    assert set(command.options) == {"who", "sides"}
    (uploaded,) = registry.payload()
    assert [option.name for option in uploaded.options] == ["who", "sides"]


def test_a_value_that_init_sets_is_fine() -> None:
    command = make({"who": models.Member}, {"where": models.Channel})
    command.who = 5
    command.where = 6

    add(command)


# A limit that is no option.


@pytest.mark.parametrize(
    ("kind", "limit", "advice"),
    [
        (int, range(1, 101), "integer(..., min_value=1, max_value=100)"),
        (float, range(5), "number(..., min_value=0, max_value=4)"),
        (int, range(0, 9, 2), "integer(..., min_value=..., max_value=...)"),
        (int, range(0), "integer(..., min_value=..., max_value=...)"),
        (int, 5, "integer(..., min_value=..., max_value=...)"),
        (int, 5.5, "integer(..., min_value=..., max_value=...)"),
        (int, [1, 2], "integer(..., choices=[...])"),
        (int, (1, 2), "integer(..., choices=[...])"),
        (str, ["a", "b"], "string(..., choices=[...])"),
        (str, {"a": "b"}, "string(..., choices=[...])"),
        (str, {"a"}, "string(..., choices=[...])"),
        (str, frozenset("a"), "string(..., choices=[...])"),
        (str, 80, "string(..., min_length=..., max_length=...)"),
        (str, slice(80), "string(..., min_length=..., max_length=...)"),
        (
            datetime.timedelta,
            datetime.timedelta(days=1),
            "duration(..., min_value=..., max_value=...)",
        ),
        (
            models.Channel,
            models.ChannelType.GUILD_TEXT,
            "whole_channel(..., channel_types=[...])",
        ),
        (commands.ChannelId, [0], "channel(..., channel_types=[...])"),
        (models.Attachment, (".png",), "attachment(..., file_types=[...])"),
        (
            int,
            msgspec.Meta(ge=1),
            "integer(..., min_value=..., max_value=...)",
        ),
        (str, msgspec.Meta(max_length=3), "string(..., min_length=..., max_"),
        (int, AtLeast(1), "integer(..., min_value=..., max_value=...)"),
    ],
)
@pytest.mark.parametrize("text", ["How many", ""])
def test_a_limit_that_nobody_reads_is_refused(
    kind, limit, advice, text
) -> None:
    async def give(context, amount) -> None: ...

    give.__annotations__["amount"] = Annotated[kind, text, limit]

    with pytest.raises(errors.SignatureError) as caught:
        commands.command("give", "Give")(give)
    found = str(caught.value)
    assert found.startswith("give: Phobos does not read ")
    assert " in the type of 'amount', so it would limit nothing. " in found
    start = "amount: Annotated["
    described = advice.replace("...", f'"{text or "..."}"', 1)
    assert start in found
    assert f"commands.{described}" in found


def test_the_advice_can_be_copied() -> None:
    async def give(
        context, amount: Annotated[int, "How many", range(1, 101)]
    ) -> None: ...

    with pytest.raises(errors.SignatureError) as caught:
        signatures.read(give)
    advice = (
        'Annotated[int, commands.integer("How many", min_value=1, '
        "max_value=100)]"
    )
    assert str(caught.value).endswith(f"Write amount: {advice}.")
    give.__annotations__["amount"] = eval(advice)
    assert signatures.read(give).options == {
        "amount": commands.integer("How many", min_value=1, max_value=100)
    }


def test_a_limit_beside_an_option_goes_into_its_brackets() -> None:
    async def give(
        context, amount: Annotated[int, commands.integer("How many"), range(9)]
    ) -> None: ...

    async def listed(context, amount: Annotated[int, range(9)]) -> None: ...

    options = {"amount": commands.integer("How many")}
    for function, more in ((give, None), (listed, options)):
        with pytest.raises(errors.SignatureError) as caught:
            signatures.read(function, options=more)
        assert str(caught.value).endswith(
            "Write min_value=0, max_value=8 into the brackets of "
            "commands.integer."
        )


@pytest.mark.parametrize(
    ("kind", "limit"),
    [
        (models.Member, [1, 2]),
        (models.Role, 5),
        (bool, (True,)),
        # Discord does not know this limit.
        (str, re.compile("[a-z]")),
        (str, msgspec.Meta(pattern="[a-z]")),
    ],
)
def test_what_has_no_limits_says_so(kind, limit) -> None:
    async def give(context, who) -> None: ...

    give.__annotations__["who"] = Annotated[kind, limit]

    with pytest.raises(errors.SignatureError) as caught:
        signatures.read(give)
    assert str(caught.value) == (
        f"give: Phobos does not read {limit!r} in the type of 'who', so it "
        "would limit nothing. Remove it, and look at the value in the "
        "command."
    )


def test_a_long_limit_is_shortened() -> None:
    async def give(context, who: Annotated[int, [*range(999)]]) -> None: ...

    with pytest.raises(errors.SignatureError) as caught:
        signatures.read(give)
    assert len(str(caught.value)) < 250


def test_notes_for_other_tools_stay_notes() -> None:
    async def give(
        context,
        a: Annotated[int, msgspec.Meta(description="How many")],
        b: Annotated[int, b"x", object(), None, AtLeast, print],
        c: shared.Shared[testing.FakeRESTClient],
        d: Annotated[shared.Shared[testing.FakeRESTClient], 5],
    ) -> None: ...

    async def hear(event: Annotated[models.Message, 5]) -> None: ...

    found = signatures.read(give)
    assert found.options == {"a": commands.integer(), "b": commands.integer()}
    assert set(found.shared) == {"c", "d"}
    # Nobody enters anything here.
    assert signatures.read_handler(hear).takes == (models.Message,)


# An option behind the =, or as the type itself.


@pytest.mark.parametrize(
    ("option", "kind", "call"),
    [
        (commands.member("Whom"), "models.Member", 'member("Whom")'),
        (commands.member, "models.Member", 'member("...")'),
        (commands.user("Whom"), "commands.UserId", 'user("Whom")'),
        (commands.string(), "str", 'string("...")'),
        (commands.duration("x"), "datetime.timedelta", 'duration("x")'),
    ],
)
def test_an_option_belongs_into_the_type(option, kind, call) -> None:
    name = call.partition("(")[0]
    text = call.partition('"')[2].partition('"')[0]
    advice = (
        f"Write who: Annotated[{kind}, commands.{call}]. If you only want a "
        f'description, Annotated[{kind}, "{text}"] is enough.'
    )

    async def behind(context, who=option) -> None: ...

    async def typed(context, who: models.Member = option) -> None: ...

    async def as_type(context, who: option) -> None: ...

    async def quoted(context, who: "commands.member('Whom')") -> None: ...

    for function in (behind, typed):
        with pytest.raises(errors.SignatureError) as caught:
            commands.command("kick", "Kick")(function)
        assert str(caught.value) == (
            f"{function.__qualname__.rpartition('>.')[2]}: commands.{name}"
            f"(...) belongs into the type of 'who', and not behind the =. "
            f"{advice}"
        )
    with pytest.raises(errors.SignatureError) as caught:
        signatures.read(as_type)
    assert str(caught.value) == (
        f"as_type: commands.{name}(...) is no type for 'who'. {advice}"
    )
    with pytest.raises(errors.SignatureError, match=r"commands.member\(...\)"):
        signatures.read(quoted)


@pytest.mark.parametrize(
    ("option", "kind", "written"),
    [
        (
            commands.integer("How many", min_value=2, default=6),
            "int",
            'integer("How many", default=6, min_value=2)',
        ),
        (
            commands.string("Which", choices=["a", "b"]),
            "str",
            'string("Which", choices=["a", "b"])',
        ),
        (
            commands.channel(channel_types=[models.ChannelType.GUILD_TEXT]),
            "commands.ChannelId",
            'channel("...", channel_types=[models.ChannelType.GUILD_TEXT])',
        ),
    ],
)
def test_the_settings_of_a_misplaced_option_stay(
    option, kind, written
) -> None:
    async def kick(context, x=option) -> None: ...

    with pytest.raises(errors.SignatureError) as caught:
        signatures.read(kick)
    assert str(caught.value).endswith(
        f"Write x: Annotated[{kind}, commands.{written}]."
    )
