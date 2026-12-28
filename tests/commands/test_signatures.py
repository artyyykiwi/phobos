"""Phobos reads plain functions, and says so when it cannot."""

from collections.abc import Sequence
import datetime
import functools
import sys
import typing
from typing import Annotated, Literal, Optional

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models
from phobos import options
from phobos import shared
from phobos import signatures

if typing.TYPE_CHECKING:
    # Python never runs this line, so the name does not exist.
    from phobos import intents as only_for_types


class Database:
    """A shared value."""


type Size = Literal["small", "large"]
type Limited = Annotated[int, options.integer(max_value=3)]
type Song = Annotated[str, "Which song"]
SIZES = ["small", "large"]


async def roll(context, sides: int = 6) -> None:
    """Roll a die.

    Args:
        context: Where to answer.
        sides: How many sides
    """


def function_with(annotation, **parameters):
    """Builds `async def play(context, x: <annotation>)`."""

    async def play(context, x) -> None: ...

    play.__annotations__["x"] = annotation
    if "default" in parameters:
        play.__defaults__ = (parameters["default"],)
    return play


@pytest.mark.parametrize(
    ("annotation", "option"),
    [
        (str, options.string()),
        (int, options.integer()),
        (float, options.number()),
        (bool, options.boolean()),
        (
            Literal["small", "large"],
            options.string(choices=["small", "large"]),
        ),
        (Literal[1, 2], options.integer(choices=[1, 2])),
        (Size, options.string(choices=["small", "large"])),
        (options.UserId, options.user()),
        (models.Member, options.member()),
        (models.Member | None, options.member(default=None)),
        (options.ChannelId, options.channel()),
        (options.RoleId, options.role()),
        (models.Attachment, options.attachment()),
        (int | None, options.integer(default=None)),
        (Optional[int], options.integer(default=None)),  # noqa: UP045
        (models.Attachment | None, options.attachment(default=None)),
        (Literal["a"] | None, options.string(choices=["a"], default=None)),
        (
            Annotated[int, options.integer("Text", min_value=2)],
            options.integer("Text", min_value=2),
        ),
        (
            Annotated[int, options.integer("Text")] | None,
            options.integer("Text", default=None),
        ),
        (
            Annotated[int | None, options.integer("Text")],
            options.integer("Text", default=None),
        ),
        (
            Annotated[int | None, options.integer(default=5)],
            options.integer(default=5),
        ),
        (
            Annotated[Size, options.string("Text")],
            options.string("Text", choices=["small", "large"]),
        ),
        (
            Annotated[
                Size, options.string(choices={"S": "small", "L": "large"})
            ],
            options.string(choices={"S": "small", "L": "large"}),
        ),
        ("int", options.integer()),
        ("options.UserId | None", options.user(default=None)),
        (Annotated[str, "Which song"], options.string("Which song")),
        (
            Annotated[models.Member | None, "Who"],
            options.member("Who", default=None),
        ),
        (
            Annotated[str, "Which song"] | None,
            options.string("Which song", default=None),
        ),
        (Annotated[Size, "How"], options.string("How", choices=SIZES)),
        (Song, options.string("Which song")),
        # Notes for other tools have never disturbed anybody.
        (Annotated[int, b"x", object(), print], options.integer()),
        (Annotated[int, "", " "], options.integer()),
        (Annotated[int, b"x", "How many"], options.integer("How many")),
        (models.User, options.whole_user()),
        (models.Channel, options.whole_channel()),
        (models.Role | None, options.whole_role(default=None)),
        (datetime.timedelta, options.duration()),
        (
            Annotated[
                models.Channel,
                options.whole_channel(
                    channel_types=[models.ChannelType.GUILD_TEXT]
                ),
            ],
            options.whole_channel(
                channel_types=[models.ChannelType.GUILD_TEXT]
            ),
        ),
    ],
)
def test_every_option_type_is_found(annotation, option) -> None:
    found = signatures.read(function_with(annotation))

    assert found.options == {"x": option}
    assert type(found.options["x"]) is type(option)
    assert found.shared == {}


def test_a_default_makes_an_option_optional() -> None:
    limited = Annotated[int, options.integer("Text", min_value=2)]

    assert signatures.read(roll).options["sides"].default == 6
    assert signatures.read(function_with(limited, default=6)).options == {
        "x": options.integer("Text", min_value=2, default=6)
    }
    assert signatures.read(function_with(int | None, default=5)).options == {
        "x": options.integer(default=5)
    }


def test_shared_values_are_found_and_are_no_options() -> None:
    async def coins(
        context,
        database: shared.Shared[Database],
        quoted: "shared.Shared[Database]",
        inside: shared.Shared["Database"],
        amount: int = 1,
        *,
        last: shared.Shared[Database],
    ) -> None: ...

    found = signatures.read(coins)

    assert list(found.options) == ["amount"]
    assert found.shared == dict.fromkeys(
        ["database", "quoted", "inside", "last"], Database
    )


def test_texts_come_from_the_docstring() -> None:
    async def warn(
        context, member: options.UserId, reason: str = "", days: int = 1
    ) -> None:
        """Warn a member.

        This text is for programmers.

        Args:
            context: Where to answer.
            member (UserId): Who to warn.

            reason: Why, in a few
                words: be kind
            days: How long...

        Returns:
            member: Nothing.
        """

    found = signatures.read(warn)

    assert found.name == "warn"
    assert found.summary == "Warn a member"
    assert {name: o.description for name, o in found.options.items()} == {
        "member": "Who to warn",
        "reason": "Why, in a few words: be kind",
        "days": "How long...",
    }


def test_the_section_can_also_be_called_arguments() -> None:
    async def play(context, x: int) -> None:
        """Play.

        Arguments:
            x: How often
        """

    assert signatures.read(play).options["x"].description == "How often"


def test_a_text_in_the_option_wins_over_the_docstring() -> None:
    async def play(
        context, x: Annotated[int, options.integer("Near")]
    ) -> None:
        """Play.

        Args:
            x: Far
        """

    assert signatures.read(play).options["x"].description == "Near"


def test_a_text_in_annotated_is_what_people_read() -> None:
    async def play(
        context, song: Annotated[str, "Which song."], volume: int = 50
    ) -> None:
        """Play.

        Args:
            song:
            volume: How loud
        """

    found = signatures.read(play).options

    # It stays exactly as somebody wrote it.
    assert found["song"].description == "Which song."
    assert found["volume"].description == "How loud"


def test_a_listed_option_and_a_text_do_not_go_together() -> None:
    async def play(context, song: Annotated[str, "Which"]) -> None: ...

    with pytest.raises(errors.SignatureError, match="a text beside its opt"):
        signatures.read(play, options={"song": options.string()})


def test_a_text_on_something_else_is_only_a_note() -> None:
    async def handle(
        event: Annotated[events.MessageCreate, "What came"],
        database: Annotated[shared.Shared[Database], "Where", "it is"],
    ) -> None: ...

    async def play(
        context: Annotated[object, "Who"],
        database: Annotated[shared.Shared[Database], "Where", "it is"],
    ) -> None: ...

    assert signatures.read_handler(handle).takes == (events.MessageCreate,)
    assert signatures.read_handler(handle).shared == {"database": Database}
    assert signatures.read(play).shared == {"database": Database}


def test_a_function_without_a_docstring_works() -> None:
    found = signatures.read(function_with(int))

    assert found.summary == ""
    assert found.options["x"].description == ""


def test_required_options_come_first() -> None:
    async def warn(
        context, note: str | None, member: options.UserId
    ) -> None: ...

    assert list(signatures.read(warn).options) == ["member", "note"]


def test_listed_options_need_no_annotations() -> None:
    async def plain(context, sides, database: shared.Shared[Database]): ...

    sides = options.integer("How many sides", default=6)
    found = signatures.read(plain, options={"sides": sides})

    assert found.options == {"sides": sides}
    assert found.shared == {"database": Database}


def test_all_styles_ask_discord_for_the_same() -> None:
    class Roll:
        sides = options.integer("How many sides", default=6)

    async def annotated(
        context, sides: Annotated[int, options.integer("How many sides")] = 6
    ) -> None: ...

    async def bare(context, sides) -> None: ...

    listed = {"sides": options.integer("How many sides", default=6)}
    asked = [
        Roll.sides,
        signatures.read(roll).options["sides"],
        signatures.read(annotated).options["sides"],
        signatures.read(bare, options=listed).options["sides"],
    ]

    for option in asked:
        assert msgspec.json.decode(
            models.encode(option.to_model("sides"))
        ) == {
            "type": 4,
            "name": "sides",
            "description": "How many sides",
        }


def test_a_listed_option_takes_the_default_of_the_parameter() -> None:
    async def plain(context, sides=6): ...

    found = signatures.read(plain, options={"sides": options.integer()})

    assert found.options == {"sides": options.integer(default=6)}


async def hidden(context, x: "only_for_types.Intents") -> None: ...
async def hidden_context(context: "only_for_types.X", x: int) -> None: ...
async def hidden_result(context, x: int) -> "only_for_types.Intents": ...
async def misspelt(context, x: "options.UserIdd") -> None: ...
async def untyped(context, x) -> None: ...
async def nothing() -> None: ...
async def only_keywords(*, context) -> None: ...
async def rest(context, *x: int) -> None: ...
async def rest_by_name(context, **x: int) -> None: ...
async def by_position(context, x: int, /) -> None: ...
async def shared_by_position(
    context, x: shared.Shared[Database], /
) -> None: ...
async def bad_name(context, userName: int) -> None: ...  # noqa: N803
def not_async(context, x: int) -> None: ...


async def lying(context, sides: int) -> None:
    """Roll.

    Args:
        side: How many sides
    """


async def dashed(context, sides: int) -> None:
    """Roll.

    Args:
        sides - How many sides
    """


async def twice_explained(
    context, sides: Annotated[int, "How many sides"]
) -> None:
    """Roll.

    Args:
        sides: How many sides
    """


class Greeter:
    """Holds a method."""

    async def greet(
        self,
        event: events.MessageCreate,
        database: shared.Shared[Database],
        prefix="!",
        *others,
    ) -> None: ...


async def talkative(context, sides: int) -> None:
    """Roll."""


talkative.__doc__ = f"Roll.\n\nArgs:\n    sides: {'x' * 101}\n"


@pytest.mark.parametrize(
    ("function", "text"),
    [
        (hidden, "hidden: .*'only_for_types'.*'x'.*top of the file"),
        (misspelt, "misspelt: .*'x'.*UserIdd"),
        (untyped, "untyped: 'x' has no type.*x: int"),
        (nothing, "nothing: .*first parameter"),
        (only_keywords, "only_keywords: .*first parameter"),
        (rest, r"rest: 'x' .*\*"),
        (rest_by_name, r"rest_by_name: 'x' .*\*"),
        (by_position, "by_position: 'x' .*/"),
        (bad_name, "bad_name: 'userName' .*small letters"),
        (not_async, "not_async: .*async def"),
        (lying, "lying: .*'side'.* Did you mean sides?"),
        (talkative, "talkative: 'sides' .*101.*100"),
        (function_with(bytes), r"play: 'x' .*bytes.*Shared\[bytes\]"),
        (function_with(list[int]), r"play: 'x' .*list\[int\].*Use str"),
        (function_with(int | str), r"play: 'x' .*int \| str"),
        (
            function_with(Annotated[models.User, options.user("Who")]),
            r"play: 'x' .*User.*commands\.whole_user.*not commands\.user\(",
        ),
        (
            function_with(Annotated[options.RoleId, options.whole_role()]),
            r"play: 'x' .*RoleId.*commands\.role\(.*not commands\.whole_role",
        ),
        (
            function_with(Annotated[datetime.timedelta, options.string()]),
            r"play: 'x' .*timedelta.*commands\.duration\(.*commands\.string",
        ),
        (
            function_with(Annotated[str, options.duration()]),
            r"play: 'x' .*str.*commands\.string\(.*commands\.duration",
        ),
        (
            function_with(Annotated[int, "Text", options.integer()]),
            "play: 'x' has a text beside its option. Write the text into",
        ),
        (
            function_with(Annotated[int, "One", "Two"]),
            "play: 'x' has two texts in Annotated",
        ),
        (
            function_with(Annotated[Song, "Another one"]),
            "play: 'x' has two texts in Annotated",
        ),
        (
            function_with(Annotated[int, "x" * 101]),
            "play: 'x' is wrong. The text has 101 characters",
        ),
        (twice_explained, "twice_explained: 'sides' has a text in Annotated"),
        (
            # Discord sees no difference, but the function gets an ID.
            function_with(Annotated[models.Member, options.user("Who")]),
            r"play: 'x' .*Member.*commands\.member.*not commands\.user",
        ),
        (
            function_with(Annotated[options.UserId, options.member("Who")]),
            r"play: 'x' .*UserId.*commands\.user.*not commands\.member",
        ),
        (function_with(models.Guild), r"play: 'x' .*Guild\..*Shared\[Guild"),
        (function_with([int]), r"play: 'x' .*\[<class 'int'>\]"),
        (function_with(Literal["a", 1]), "play: 'x' .*Literal"),
        (function_with(Literal[True]), "play: 'x' .*Literal"),
        (
            function_with(Annotated[int, options.string("Text")]),
            r"play: 'x' .*int.*commands\.integer.*commands\.string",
        ),
        (
            function_with(Annotated[int, options.integer]),
            r"play: .*'x' .*brackets.*commands\.integer\(\.\.\.\)",
        ),
        (
            function_with(Annotated[models.Member, options.member]),
            r"play: .*'x' .*brackets.*commands\.member\(\.\.\.\)",
        ),
        (
            function_with(
                Annotated[int, options.integer(max_value=3), options.integer()]
            ),
            "play: .*'x' .*two options",
        ),
        (
            function_with(Annotated[Limited, options.integer("Text")]),
            "play: .*'x' .*two options",
        ),
        (
            function_with(Annotated[shared.Shared[Database], options.user()]),
            "play: 'x' .*shared value.*option too",
        ),
        (
            function_with(Annotated[Size, options.string(choices=["other"])]),
            "play: 'x' .*choices",
        ),
        (
            function_with(
                Annotated[int, options.integer(default=5)], default=6
            ),
            "play: 'x' .*two defaults",
        ),
        (
            function_with(
                Annotated[int, options.integer(min_value=2)], default=1
            ),
            "play: 'x' .*default.*at least 2",
        ),
        (
            function_with(Annotated[Size, options.string(autocomplete=True)]),
            "play: 'x' .*autocomplete",
        ),
        (function_with(Literal[tuple(range(26))]), "play: 'x' .*26 choices"),
        (function_with(shared.Shared), r"play: 'x' .*Shared\["),
        (
            function_with(shared.Shared[Database], default=None),
            "'x' .*default",
        ),
        (function_with(shared.Shared[Database] | None), r"'x' .*Shared\["),
        (function_with(shared.Shared[Database | None]), r"'x' .*Shared\["),
        (function_with(shared.Shared[typing.Any]), r"'x' .*Shared\["),
        (dashed, "dashed: .*'sides - How many sides'.*name: text"),
        (Greeter.greet, "Greeter.greet: .*method.*outside the class"),
    ],
)
def test_a_problem_names_the_function_the_parameter_and_the_fix(
    function, text
) -> None:
    with pytest.raises(errors.SignatureError, match=text):
        signatures.read(function)


async def no_context(sides: int = 6) -> None: ...
async def no_context_id(x: options.UserId, reason: str = "") -> None: ...
async def no_context_object(x: models.User) -> None: ...
async def no_context_size(x: Size | None) -> None: ...
async def no_context_limited(x: Limited) -> None: ...
async def no_context_shared(x: shared.Shared[Database]) -> None: ...


@pytest.mark.parametrize(
    ("function", "text"),
    [
        (no_context, "no_context: .*must be the context.*'sides' is int"),
        (no_context_id, "must be the context.*'x' is UserId"),
        (no_context_object, "must be the context.*'x' is User"),
        (no_context_size, "must be the context.*'x' is Literal"),
        (no_context_limited, "must be the context.*'x' is int"),
        (no_context_shared, r"must be the context.*'x' is .*Database"),
    ],
)
def test_a_forgotten_context_raises(function, text) -> None:
    # Phobos would pass the context into the option, and lose the option.
    with pytest.raises(errors.SignatureError, match=text):
        signatures.read(function)


def test_the_context_can_have_any_other_type() -> None:
    async def by_class(context: Database, x: int) -> None: ...
    async def by_any(context: typing.Any, x: int) -> None: ...
    async def by_union(context: Database | None, x: int) -> None: ...

    for function in (by_class, by_any, by_union):
        assert list(signatures.read(function).options) == ["x"]


def test_types_that_are_not_needed_may_be_hidden() -> None:
    assert list(signatures.read(hidden_context).options) == ["x"]
    assert list(signatures.read(hidden_result).options) == ["x"]


async def plain_roll(context, sides) -> None: ...


@pytest.mark.parametrize(
    ("function", "listed", "text"),
    [
        (
            plain_roll,
            {"sides": options.integer(), "side": options.integer()},
            "plain_roll: .*'side'.* Did you mean sides?",
        ),
        (plain_roll, {}, "plain_roll: 'sides' has no type.*options"),
        (roll, {"sides": options.string()}, r"roll: 'sides' .*commands\.int"),
        (plain_roll, {"context": options.string()}, "plain_roll: .*'context'"),
        (
            function_with(shared.Shared[Database]),
            {"x": options.string()},
            "play: 'x' .*shared",
        ),
    ],
)
def test_listed_options_must_fit_the_parameters(
    function, listed, text
) -> None:
    with pytest.raises(errors.SignatureError, match=text):
        signatures.read(function, options=listed)


FUTURE = """
from __future__ import annotations
async def play(context, x: int, y: Hidden): ...
"""
LAZY = "async def play(context, x: int, y: Hidden) -> Hidden: ..."


@pytest.mark.parametrize(
    "source",
    [
        FUTURE,
        pytest.param(
            LAZY,
            marks=pytest.mark.skipif(
                sys.version_info < (3, 14),
                reason="Older versions stop here by themselves.",
            ),
        ),
    ],
)
def test_annotations_that_python_reads_later(source) -> None:
    space: dict[str, typing.Any] = {}
    exec(compile(source, "bot.py", "exec", dont_inherit=True), space)

    with pytest.raises(errors.SignatureError, match=r"play: .*'Hidden'.*'y'"):
        signatures.read(space["play"])
    space["Hidden"] = str
    assert list(signatures.read(space["play"]).options) == ["x", "y"]


def test_a_handler_has_an_event_and_shared_values() -> None:
    found = signatures.read_handler(Greeter().greet)

    assert found.name == "Greeter.greet"
    assert found.takes == (events.MessageCreate,)
    assert found.shared == {"database": Database}


async def one_type(x: events.MessageCreate) -> None: ...
async def two_types(x: events.MessageCreate | models.User) -> None: ...
async def alias_in_union(x: "Both | int | None") -> None: ...
async def no_type(x) -> None: ...
async def every_type(x: typing.Any) -> None: ...
async def generic[T: events.MessageEvent](x: T) -> None: ...
async def free_generic[T](x: T) -> None: ...
async def list_of(x: list[int]) -> None: ...
async def pass_on(*everything) -> None: ...


type Both = str | models.User


@pytest.mark.parametrize(
    ("function", "takes"),
    [
        (one_type, (events.MessageCreate,)),
        (two_types, (events.MessageCreate, models.User)),
        (alias_in_union, (str, models.User, int, type(None))),
        (no_type, (object,)),
        (every_type, (object,)),
        (generic, (events.MessageEvent,)),
        (free_generic, (object,)),
        (list_of, (list,)),
        (pass_on, (object,)),
    ],
)
def test_a_handler_says_what_it_takes(function, takes) -> None:
    assert signatures.read_handler(function).takes == takes


class HasName(typing.Protocol):
    """Anything with a name."""

    username: str


async def by_protocol(x: HasName) -> None: ...


def test_a_handler_can_be_asked_whether_a_value_fits() -> None:
    def accepts(function, kind: type) -> bool:
        return signatures.read_handler(function).accepts(kind)

    assert accepts(one_type, events.MessageCreate)
    assert not accepts(one_type, events.MessageEvent)
    assert accepts(generic, events.MessageCreate)
    assert accepts(two_types, models.User)
    assert accepts(no_type, models.User)
    assert accepts(by_protocol, models.User)
    assert not accepts(list_of, models.User)


def test_a_type_variable_is_found_when_python_reads_later() -> None:
    space: dict[str, typing.Any] = {"events": events}
    source = """
from __future__ import annotations
async def greet[E: events.MessageEvent](event: E) -> None: ...
"""
    exec(compile(source, "bot.py", "exec", dont_inherit=True), space)

    found = signatures.read_handler(space["greet"])

    assert found.takes == (events.MessageEvent,)


def test_a_right_click_gives_two_values() -> None:
    async def hello(
        context, person: models.User, database: shared.Shared[Database]
    ) -> None: ...

    async def hidden_context(
        context: "only_for_types.X", person: models.User
    ) -> None: ...

    async def hidden_person(context, person: "only_for_types.X") -> None: ...

    found = signatures.read_handler(hello, given=2)

    assert found.shared == {"database": Database}
    assert found.takes == (models.User,)
    hidden = signatures.read_handler(hidden_context, given=2)
    assert hidden.takes == (models.User,)
    with pytest.raises(errors.SignatureError, match=r"'person'.*top of the"):
        signatures.read_handler(hidden_person, given=2)
    with pytest.raises(errors.SignatureError, match=r"hello: .*'person'"):
        signatures.read_handler(hello)
    with pytest.raises(errors.SignatureError, match=r"untyped: .*3 param"):
        signatures.read_handler(untyped, given=3)


async def test_values_can_come_by_their_name() -> None:
    async def submit(
        context, *, reason: str, number: shared.Shared[int], untyped
    ) -> str:
        return f"{context} {reason} {number} {untyped}"

    async def number(context, reason: int) -> None: ...

    async def missing(context, resons: str = "") -> None: ...

    async def hidden(context, reason: "only_for_types.X") -> None: ...

    async def by_position(context, reason: str, /) -> None: ...

    values = shared.Values()
    values.put(int, 5)
    named = {"reason": str, "untyped": str}

    function = signatures.SharedFunction(submit, given=(str,), named=named)

    assert function.needs == {"number": int}
    text = await function.call(values, "me", reason="spam", untyped="x")
    assert text == "me spam 5 x"
    for wrong, expected in [
        (number, "number: 'reason' gets str, but its type is int"),
        (missing, "missing: it needs a parameter 'reason'.*mean resons"),
        (hidden, "'only_for_types'"),
        (by_position, "by_position: 'reason' .*/"),
    ]:
        with pytest.raises(errors.SignatureError, match=expected):
            signatures.SharedFunction(
                wrong, given=(str,), named={"reason": str}
            )


async def literal_event(x: Literal["a"]) -> None: ...
async def number_event(x: 5) -> None: ...
async def hidden_alias(x: "Hidden | int | str") -> None: ...


type Hidden = only_for_types.Intents


@pytest.mark.parametrize(
    ("function", "text"),
    [
        (hidden, "hidden: .*'only_for_types'.*'x'.*top of the file"),
        (function_with(int), r"play: .*'x'.*shared\.Shared\["),
        (untyped, r"untyped: .*'x'.*shared\.Shared\["),
        (nothing, "nothing: .*first parameter"),
        (not_async, "not_async: .*async def"),
        (shared_by_position, "shared_by_position: 'x' .*/"),
        (Greeter.greet, "Greeter.greet: .*method.*listeners.listen"),
        (literal_event, "literal_event: .*'x'.*Literal.*no class"),
        (number_event, "number_event: .*'x'.*5.*no class"),
        (hidden_alias, "hidden_alias: .*'x'.*only_for_types"),
    ],
)
def test_a_handler_that_asks_for_more_is_refused(function, text) -> None:
    with pytest.raises(errors.SignatureError, match=text):
        signatures.read_handler(function)


def test_wrapped_functions_and_partials_are_read_too() -> None:
    def quietly(function):
        @functools.wraps(function)
        async def wrapper(*args, **kwargs):
            return await function(*args, **kwargs)

        return wrapper

    async def greet(prefix, event: events.MessageCreate) -> None: ...

    assert signatures.read(quietly(roll)).name == "roll"
    assert signatures.read(quietly(roll)).options["sides"].default == 6
    found = signatures.read_handler(functools.partial(greet, "!"))
    assert found.name.endswith("greet")
    assert found.takes == (events.MessageCreate,)


def test_a_partial_fills_its_own_parameters() -> None:
    async def coins(
        context, database: shared.Shared[Database], amount: int = 1
    ) -> None: ...

    filled = functools.partial(coins, database=Database())

    assert signatures.read(filled).shared == {}
    assert list(signatures.read(filled).options) == ["amount"]
    assert signatures.read_handler(filled).shared == {}


@pytest.mark.parametrize(
    ("kind", "option"),
    [
        (int, options.integer(choices=[1, 2])),
        (str, options.string(choices={"Small": "s"})),
        (float, options.number(choices=[0.5])),
    ],
)
def test_choices_can_stand_only_in_the_option(kind, option) -> None:
    signature = signatures.read(function_with(Annotated[kind, option]))

    assert signature.options["x"].choices == option.choices


# Functions that run with shared values.


async def test_a_function_gets_its_values_and_closes_them() -> None:
    values = shared.Values()
    log = []

    class Open:
        async def __aenter__(self) -> Database:
            log.append("open")
            return Database()

        async def __aexit__(self, *error) -> None:
            log.append("closed")

    async def handler(
        name: str, event: events.Event, database: shared.Shared[Database]
    ) -> str:
        log.append(type(database))
        return name

    values.put_opener(Database, Open)
    function = signatures.SharedFunction(handler, given=(str, events.Event))

    assert await function.call(values, "x", events.Resumed()) == "x"
    assert log == ["open", Database, "closed"]
    assert function.needs == {"database": Database}
    assert function.name.endswith("handler")


def test_a_function_for_another_value_is_refused() -> None:
    async def handler(name: str, number: int) -> None: ...

    signatures.SharedFunction(handler, given=(str, int))
    with pytest.raises(errors.SignatureError, match=r"gets str.*int"):
        signatures.SharedFunction(handler, given=(str, str))


def test_every_value_but_the_first_is_compared() -> None:
    async def handler(
        context: "only_for_types.X", number: int, *words: str
    ) -> None: ...

    # Nobody has to import the context for more than the type checker.
    signatures.SharedFunction(handler, given=(str, int))
    signatures.SharedFunction(handler, given=(str, int, str, str))
    for given, expected in [
        ((str, str, str), "handler gets str, but .* the type int"),
        ((str, int, int), "handler gets int, but .* the type str"),
        ((str, int, str, int), "handler gets int, but .* the type str"),
    ]:
        with pytest.raises(errors.SignatureError, match=expected):
            signatures.SharedFunction(handler, given=given)


def test_every_parameter_can_be_looked_at() -> None:
    async def handler(
        context,
        picked: Sequence[models.User],
        untyped,
        database: shared.Shared[Database],
        number: int | None = None,
    ) -> None: ...

    found = signatures.read_parameters(handler)

    assert [each.name for each in found] == [
        "context",
        "picked",
        "untyped",
        "database",
        "number",
    ]
    assert found[1].type == Sequence[models.User]
    assert found[2].type is object
    assert [each.is_shared for each in found] == [False] * 3 + [True, False]
    assert [each.is_required for each in found] == [True] * 4 + [False]
