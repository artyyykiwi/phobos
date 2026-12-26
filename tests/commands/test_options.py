"""What a command can ask for, and what people may answer."""

import copy

import msgspec
import pytest

from phobos import errors
from phobos import models
from phobos import options


class Roll:
    """A command in the class style, without the command part."""

    sides = options.integer("How many sides", default=6, min_value=2)
    member = options.user("Who rolls")
    note = options.string("A note", default=None)


def sent(option: options.Option, name: str = "x") -> object:
    """Returns the JSON that Discord would get."""
    return msgspec.json.decode(models.encode(option.to_model(name)))


def test_an_attribute_has_its_default_until_someone_enters_a_value() -> None:
    first, second = Roll(), Roll()
    vars(first)["sides"] = 20

    assert first.sides == 20
    assert copy.copy(first).sides == 20
    assert second.sides == 6
    assert second.note is None


def test_on_the_class_the_attribute_is_the_option() -> None:
    assert isinstance(Roll.sides, options.Option)
    assert Roll.sides.default == 6
    assert not Roll.sides.is_required
    assert Roll.member.is_required


def test_a_required_option_without_a_value_says_why() -> None:
    class LoudRoll(Roll):
        """Inherits its options."""

    with pytest.raises(errors.NoValueError, match=r"^Roll\.member "):
        _ = Roll().member
    with pytest.raises(errors.NoValueError, match=r"^LoudRoll\.member "):
        _ = LoudRoll().member
    assert not hasattr(Roll(), "member")


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        (options.string("Text"), {"type": 3, "required": True}),
        (
            options.string("Text", default="", max_length=200),
            {"type": 3, "max_length": 200},
        ),
        (
            options.string("Text", autocomplete=True, default=None),
            {"type": 3, "autocomplete": True},
        ),
        (
            options.string("Text", choices=["small", "large"]),
            {
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "small", "value": "small"},
                    {"name": "large", "value": "large"},
                ],
            },
        ),
        (
            options.integer("Text", default=6, min_value=0, max_value=9),
            {"type": 4, "min_value": 0, "max_value": 9},
        ),
        (
            options.integer("Text", choices={"One": 1}),
            {
                "type": 4,
                "required": True,
                "choices": [{"name": "One", "value": 1}],
            },
        ),
        (options.boolean("Text", default=False), {"type": 5}),
        (options.user("Text"), {"type": 6, "required": True}),
        (options.channel("Text"), {"type": 7, "required": True}),
        (options.role("Text", default=None), {"type": 8}),
        (
            options.number("Text", min_value=0.5),
            {"type": 10, "required": True, "min_value": 0.5},
        ),
        (options.member("Text"), {"type": 6, "required": True}),
        (options.attachment("Text"), {"type": 11, "required": True}),
    ],
)
def test_discord_gets_every_kind(option, expected) -> None:
    assert sent(option) == {"name": "x", "description": "Text"} | expected


def test_without_a_text_people_read_the_name() -> None:
    # Discord refuses an option without a description.
    assert sent(options.string(), "first_name") == {
        "type": 3,
        "name": "first_name",
        "description": "first name",
        "required": True,
    }


@pytest.mark.parametrize(
    ("option", "raw", "value"),
    [
        (options.string(), "hi", "hi"),
        (options.integer(), 5, 5),
        (options.number(), 5, 5.0),
        (options.boolean(), False, False),
        (options.user(), "123", options.UserId(123)),
        (options.channel(), "123", options.ChannelId(123)),
        (options.role(), "123", options.RoleId(123)),
        (options.string(choices={"A": "b", "B": "a"}), "b", "b"),
        (options.integer(), 2**53 - 1, 2**53 - 1),
        (options.integer(), 1 - 2**53, 1 - 2**53),
        (options.number(), 2.0**53, 2.0**53),
        (options.number(), -(2.0**53), -(2.0**53)),
    ],
)
def test_values_from_discord(option, raw, value) -> None:
    found = option.read("x", raw)

    assert found == value
    assert type(found) is type(value)


def test_a_file_comes_as_an_object() -> None:
    file = models.Attachment(id=models.Snowflake(1), filename="a.txt")

    assert options.attachment().read("x", file) is file
    with pytest.raises(errors.BadValueError, match="must be a file"):
        options.attachment().read("x", "1")


@pytest.mark.parametrize(
    ("option", "text", "value"),
    [
        (options.string(), "don't", "don't"),
        (options.string(max_length=5), "don't", "don't"),
        (options.integer(min_value=2, max_value=5), "2", 2),
        (options.integer(min_value=2, max_value=5), "5", 5),
        (options.integer(), "-5", -5),
        (options.number(), "2.5", 2.5),
        (options.number(), "2", 2.0),
        (options.boolean(), "Yes", True),
        (options.boolean(), "off", False),
        (options.user(), "<@123>", options.UserId(123)),
        (options.user(), "<@!123>", options.UserId(123)),
        (options.user(), str(2**64 - 1), options.UserId(2**64 - 1)),
        (options.user(), "123", options.UserId(123)),
        (options.channel(), "<#123>", options.ChannelId(123)),
        (options.role(), "<@&123>", options.RoleId(123)),
        (options.string(choices=["small", "large"]), "LARGE", "large"),
        (options.integer(choices={"One": 1, "Two": 2}), "two", 2),
        (options.integer(choices={"One": 1, "Two": 2}), "2", 2),
        (options.string(choices={"A": "b", "B": "a"}), "b", "a"),
        (options.integer(choices={"A": 1, "a": 2}), "A", 1),
        (options.integer(choices={"A": 1, "a": 2}), "a", 2),
        (options.number(choices=[1, 2.5]), "1", 1.0),
    ],
)
def test_text_from_a_chat_message(option, text, value) -> None:
    found = option.parse("x", text)

    assert found == value
    assert type(found) is type(value)


@pytest.mark.parametrize(
    ("option", "text", "answer"),
    [
        (options.integer(), "x", "`x` must be a whole number."),
        (options.integer(), "2.5", "`x` must be a whole number."),
        (options.number(), "x", "`x` must be a number."),
        (options.number(max_value=5), "nan", "`x` must be a number."),
        (options.number(), "inf", "`x` must be a number."),
        (options.boolean(), "maybe", "`x` must be yes or no."),
        (options.user(), "<@&1>", "`x` must be a person."),
        (options.user(), "<@0>", "`x` must be a person."),
        (options.user(), str(2**64), "`x` must be a person."),
        (options.channel(), "0", "`x` must be a channel."),
        (options.role(), "<@&0>", "`x` must be a role."),
        (options.channel(), "<@1>", "`x` must be a channel."),
        (options.role(), "<@1>", "`x` must be a role."),
        (options.member(), "7", "`x` must be a person from this server."),
        (options.attachment(), "a.txt", "`x` must be a file."),
        (options.integer(max_value=200), "999", "`x` can be at most 200."),
        (options.integer(min_value=2), "1", "`x` must be at least 2."),
        (options.number(min_value=0.5), "0", "`x` must be at least 0.5."),
        (
            options.string(max_length=3),
            "four",
            "`x` can have at most 3 characters.",
        ),
        (
            options.integer(choices={"One": 1, "Two": 2}),
            "three",
            "`x` must be one of these: One, Two.",
        ),
        (
            # Discord allows no larger whole number than this.
            options.integer(),
            str(2**53),
            "`x` can be at most 9007199254740991.",
        ),
        (
            options.integer(),
            str(-(2**53)),
            "`x` must be at least -9007199254740991.",
        ),
    ],
)
def test_a_wrong_text_gets_a_readable_answer(option, text, answer) -> None:
    with pytest.raises(errors.BadValueError) as caught:
        option.parse("x", text)

    assert str(caught.value) == answer


@pytest.mark.parametrize(
    ("option", "value"),
    [
        (options.integer(max_value=5), 6),
        (options.integer(), True),
        (options.integer(), "5"),
        (options.string(), 5),
        (options.number(), True),
        (options.boolean(), 1),
        (options.user(), "somebody"),
        (options.string(choices=["a"]), "b"),
        (options.number(), 2.0**53 + 2),
        pytest.param(options.number(), 10**400, id="400 digits"),
        (options.number(), float("nan")),
    ],
)
def test_wrong_values_from_discord_are_refused(option, value) -> None:
    with pytest.raises(errors.BadValueError, match="`x` "):
        option.read("x", value)


@pytest.mark.parametrize(
    ("build", "text"),
    [
        (lambda: options.string("x" * 101), "101.*100"),
        (lambda: options.string(max_length=0), "max_length"),
        (lambda: options.string(max_length=6001), "max_length"),
        (lambda: options.string(max_length=2, default="abc"), "default"),
        (lambda: options.integer(min_value=2, default=1), "default"),
        (lambda: options.integer(min_value=2, max_value=1), "min_value"),
        (lambda: options.integer(min_value=2, default=0), "default"),
        (lambda: options.string(choices=["a"], default="b"), "default"),
        (lambda: options.integer(min_value=-(2**53)), "min_value.*at least"),
        (lambda: options.integer(max_value=2**53), "max_value.*at most"),
        (lambda: options.integer(max_value=1.5), "max_value.*whole"),
        (lambda: options.number(max_value=float("inf")), "max_value.*number"),
        (lambda: options.integer(choices=[2**53]), "at most"),
        (lambda: options.integer(choices=["a"]), "`a` must be a whole"),
        (lambda: options.string(choices=[1]), "`1` must be text"),
        (lambda: options.integer(choices=[1], min_value=5), "at least 5"),
        (lambda: options.string(choices=["abc"], max_length=2), "at most 2"),
        (lambda: options.string(choices=list(map(str, range(26)))), "25"),
        (lambda: options.string(choices=["a", "a"]), "same name"),
        (lambda: options.string(choices=[""]), "choice"),
        (lambda: options.string(choices={"a": "x" * 101}), "choice"),
        (
            lambda: options.string(choices=["a"], autocomplete=True),
            "autocomplete",
        ),
    ],
)
def test_a_mistake_in_an_option_raises_at_once(build, text) -> None:
    with pytest.raises(ValueError, match=text):
        build()


def test_the_limits_of_discord_are_allowed() -> None:
    most = 2**53 - 1

    option = options.integer(
        min_value=-most, max_value=most, choices=[-most, most]
    )

    assert option.parse("x", str(most)) == most
    assert options.integer(min_value=2, max_value=2).parse("x", "2") == 2


def test_the_answer_for_a_wrong_choice_fits_into_a_message() -> None:
    choices = [f"{number:0100}" for number in range(25)]

    with pytest.raises(errors.BadValueError) as caught:
        options.string(choices=choices).parse("x", "other")

    assert len(str(caught.value)) < 2000
    assert choices[0] in str(caught.value)
    assert "..." in str(caught.value)


def test_the_longest_allowed_option_works() -> None:
    choices = [f"{number:0100}" for number in range(25)]

    option = options.string("x" * 100, choices=choices, max_length=6000)

    assert option.to_model("x" * 32).required


def test_required_options_come_first() -> None:
    arranged = options.arrange(
        {
            "a": options.string(default="x"),
            "b": options.string(),
            "c": options.string(default=None),
            "d": options.string(),
        }
    )

    assert list(arranged) == ["b", "d", "a", "c"]


def test_more_than_25_options_are_refused() -> None:
    many = {f"o{number}": options.string() for number in range(26)}

    with pytest.raises(ValueError, match="26 options"):
        options.arrange(many)
    del many["o0"]
    assert len(options.arrange(many)) == 25


@pytest.mark.parametrize(
    "name", ["a", "first_name", "größe-2", "ชื่อ", "हिन्दी", "x" * 32]
)
def test_names_that_discord_accepts(name) -> None:
    options.check_name(name)


@pytest.mark.parametrize(
    "name", ["", "userName", "two words", "a.b", "x" * 33]
)
def test_names_that_discord_refuses(name) -> None:
    with pytest.raises(ValueError, match="small letters"):
        options.check_name(name)


def test_ids_are_ids() -> None:
    assert f"<@{options.UserId(5)}>" == "<@5>"
    assert models.encode(options.RoleId(5)) == b'"5"'
