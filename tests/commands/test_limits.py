"""What people may pick and write, checked by Discord and by Phobos."""

from collections.abc import AsyncIterator
import datetime
from typing import Annotated, Any, override

import msgspec
import pytest

from commands import stages
from phobos import commands
from phobos import errors
from phobos import interactions
from phobos import models
from phobos import options
from phobos import permissions
from phobos import testing

Kind = models.ChannelType
Time = datetime.timedelta
minutes = datetime.timedelta(minutes=1)
WRONG_TIME = "`x` must be a time such as 10m, 2h30m or 1d."


@pytest.fixture
async def stage() -> AsyncIterator[stages.Stage]:
    async with stages.open_stage() as stage:
        yield stage


def sent(option: options.Option) -> dict[str, Any]:
    """Returns the JSON that Discord would get, without the name."""
    found = msgspec.json.decode(models.encode(option.to_model("x")))
    del found["name"], found["description"]
    return found


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        (
            options.string(min_length=2, max_length=5),
            {"type": 3, "required": True, "min_length": 2, "max_length": 5},
        ),
        (
            options.string(default="", min_length=0),
            {"type": 3, "min_length": 0},
        ),
        (
            options.channel(
                default=None, channel_types=[Kind.GUILD_TEXT, Kind.GUILD_TEXT]
            ),
            {"type": 7, "channel_types": [0]},
        ),
        (
            options.whole_channel(channel_types=(Kind.GUILD_FORUM,)),
            {"type": 7, "required": True, "channel_types": [15]},
        ),
        (
            options.attachment(default=None, file_types=["image", ".PDF"]),
            {"type": 11, "file_types": ["image", ".PDF"]},
        ),
        (options.whole_user(), {"type": 6, "required": True}),
        (options.whole_role(default=None), {"type": 8}),
        (options.duration(min_value=minutes), {"type": 3, "required": True}),
    ],
)
def test_discord_hears_about_every_limit(option, expected) -> None:
    assert sent(option) == expected


@pytest.mark.parametrize(
    ("make", "text"),
    [
        (
            lambda: options.string(min_length=-1),
            "min_length must be 0 to 6000",
        ),
        (lambda: options.string(min_length=6001), "min_length must be 0 to"),
        (lambda: options.string(max_length=0), "max_length must be 1 to"),
        (
            lambda: options.string(min_length=5, max_length=4),
            "min_length is larger than max_length",
        ),
        (
            lambda: options.string(min_length=3, default="ab"),
            "`default` must have at least 3 characters",
        ),
        (
            lambda: options.channel(channel_types=Kind.GUILD_TEXT),
            r"must be a list of kinds, such as \[models\.ChannelType",
        ),
        (lambda: options.channel(channel_types=[0]), "a list of kinds"),
        (lambda: options.whole_channel(channel_types="text"), "a list of kin"),
        (lambda: options.attachment(file_types="image"), "must be a list of"),
        (lambda: options.attachment(file_types=["png"]), "'png' is no type"),
        (
            lambda: options.attachment(file_types=[".pdf", ".PDF"]),
            "the same one twice",
        ),
        (
            lambda: options.attachment(
                file_types=[f".{n}" for n in range(11)]
            ),
            "a list of up to 10",
        ),
        (lambda: options.duration(min_value=Time()), "min_value must be a d"),
        (lambda: options.duration(max_value=-minutes), "max_value must be a"),
        (lambda: options.duration(max_value="10m"), "a datetime.timedelta of"),
        (
            lambda: options.duration(min_value=Time(milliseconds=1500)),
            "whole seconds",
        ),
        (lambda: options.duration(max_value=Time.max), "than 1000 years"),
        (
            lambda: options.duration(min_value=2 * minutes, max_value=minutes),
            "min_value is larger than max_value",
        ),
        (
            lambda: options.duration(min_value=minutes, default=Time()),
            "`default` must be at least 1m",
        ),
        (lambda: options.duration(default=-minutes), "`default` must be a t"),
        (lambda: options.duration(default=5), "`default` must be a time"),
    ],
)
def test_a_limit_that_makes_no_sense_raises(make, text) -> None:
    with pytest.raises(ValueError, match=text):
        make()


# When the value arrives.


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("ab", "`x` must have at least 3 characters."),
        ("abc", None),
        ("abcdef", "`x` can have at most 5 characters."),
    ],
)
async def test_a_short_text_is_refused_everywhere(stage, text, answer) -> None:
    @stage.registry.command()
    async def name(
        context: interactions.Context,
        x: Annotated[str, commands.string(min_length=3, max_length=5)],
    ) -> None:
        """Choose a name."""
        await context.respond("Fine")

    slash = await stage.use(stage.ada, "name", x=text)
    (chat,) = await stage.say(stage.ada, f"!name {text}")
    assert slash == (answer or "Fine")
    assert chat == (f"{answer} Usage: `!name <x>`" if answer else "Fine")


@commands.command()
async def by_id(
    context: interactions.Context,
    x: Annotated[
        commands.ChannelId,
        commands.channel(
            channel_types=[Kind.GUILD_TEXT, Kind.ANNOUNCEMENT_THREAD]
        ),
    ],
) -> None:
    """Take the ID."""
    await context.respond("Fine")


class ByObject(commands.Command):
    name = "by_object"
    description = "Take the channel"
    x = commands.whole_channel(
        channel_types=[Kind.GUILD_TEXT, Kind.ANNOUNCEMENT_THREAD]
    )

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("Fine")


@pytest.mark.parametrize("command", [by_id, ByObject()])
async def test_a_channel_of_another_kind_is_refused_everywhere(
    stage, caplog, command
) -> None:
    stage.registry.add(command)
    see = int(permissions.Permissions.VIEW_CHANNEL)
    for number, kind in ((6, 0), (7, 2), (8, 10), (stages.HERE, 2)):
        stage.discord.add_channel(number, kind=kind)
        stage.discord.permissions[number, stage.ada.id] = see
    refusal = (
        "`x` must be one of these kinds of channels: text, announcement "
        "thread."
    )

    for number, answer in (
        (6, "Fine"),
        (7, refusal),
        (8, "Fine"),
        # Where they write, the kind counts too.
        (stages.HERE, refusal),
    ):
        name = command.name
        assert await stage.use(stage.ada, name, x=str(number)) == answer
        (chat,) = await stage.say(stage.ada, f"!{name} {number}")
        assert chat.removesuffix(f" Usage: `!{name} <x>`") == answer
    # Discord would never send the wrong kind for the newest upload.
    assert "Discord has another form of" in caplog.text


async def test_a_channel_that_nobody_knows_is_refused(stage) -> None:
    stage.registry.add(by_id)
    await stage.upload()
    raw = stage.ada.use("by_id", x="6")
    raw["data"]["resolved"] = {}

    assert "one of these kinds" in await stage.send(stage.ada, raw)


@pytest.mark.parametrize(
    ("file", "is_fine"),
    [
        ({"filename": "a.PDF"}, True),
        ({"filename": "a.pdf.exe"}, False),
        ({"filename": "pdf"}, False),
        ({"filename": "a.png"}, True),
        ({"filename": "a.zzz"}, False),
        # Python does not know this one, but Discord says what it is.
        ({"filename": "a.zzz", "content_type": "image/zzz"}, True),
        ({"filename": "a.mp4", "content_type": "video/mp4"}, False),
        ({"filename": "a.txt", "content_type": "imagery/x"}, False),
    ],
)
async def test_a_file_of_another_type_is_refused_everywhere(
    stage, file, is_fine
) -> None:
    @stage.registry.command()
    async def send(
        context: interactions.Context,
        x: Annotated[
            models.Attachment,
            commands.attachment(file_types=["image", ".pdf"]),
        ],
    ) -> None:
        """Send a file."""
        await context.respond("Fine")

    refusal = "`x` must be one of these files: image, .pdf."
    await stage.upload()
    raw = stage.ada.use("send", x="14")
    file = {"id": "14", "size": 1} | file
    raw["data"]["resolved"]["attachments"]["14"] = file

    slash = await stage.send(stage.ada, raw)
    (chat,) = await stage.say(stage.ada, "!send", attachments=[file])
    assert slash == ("Fine" if is_fine else refusal)
    assert chat == (slash if is_fine else f"{refusal} Usage: `!send <x>`")


# Spans of time.


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("10m", 10 * minutes),
        ("2h30m", 150 * minutes),
        ("30m2h", 150 * minutes),
        ("1d", Time(days=1)),
        ("90s", Time(seconds=90)),
        ("1w", Time(days=7)),
        ("1w2d3h4m5s", Time(days=9, hours=3, minutes=4, seconds=5)),
        ("2 H 30 M", 150 * minutes),
        ("  2h  30m  ", 150 * minutes),
        ("0h5m", 5 * minutes),
        ("007m", 7 * minutes),
        ("365000d", Time(days=365_000)),
    ],
)
def test_people_write_a_time_as_they_like(text, value) -> None:
    option = options.duration()

    assert option.parse("x", text) == value
    assert option.read("x", text) == value


@pytest.mark.parametrize(
    "text",
    [
        "",
        "0",
        "0m",
        "0d0h",
        "10",
        "10 5m",
        "-5m",
        "+5m",
        "m",
        "5x",
        "5 minutes",
        "1.5h",
        "1,5h",
        "5m5m",
        "5m 10m",
        "٣m",
        "²m",
        "5m!",
        "tomorrow",
        "365001d",
        "9" * 30 + "w",
        "9" * 5000 + "s",
        "1" * 6000,
        "1 " * 3000,
        "1m" * 3000,
    ],
)
def test_everything_else_is_no_time(text) -> None:
    option = options.duration(max_value=Time(days=1))

    for read in (option.parse, option.read):
        with pytest.raises(errors.BadValueError) as caught:
            read("x", text)
        assert str(caught.value) == WRONG_TIME


def test_the_longest_time_still_fits_into_the_calendar() -> None:
    longest = options.duration().parse("x", "365000d")

    assert datetime.datetime(2026, 12, 28, tzinfo=datetime.UTC) + longest


@pytest.mark.parametrize("value", [5, None, True, 5.0, ["5m"]])
def test_discord_can_send_only_text_for_a_time(value) -> None:
    with pytest.raises(errors.BadValueError, match="must be a time"):
        options.duration().read("x", value)


@commands.command()
async def mute(
    context: interactions.Context,
    x: datetime.timedelta = datetime.timedelta(),
) -> None:
    """Mute somebody."""
    await context.respond(f"{x}")


class Mute(commands.Command):
    name = "mute"
    description = "Mute somebody"
    x = commands.duration(default=Time())

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.x}")


class ShortMute(Mute):
    x = commands.duration(
        "How long", min_value=2 * minutes, max_value=Time(days=28, seconds=1)
    )


@pytest.mark.parametrize("command", [mute, Mute()])
async def test_a_command_gets_a_timedelta(stage, command) -> None:
    stage.registry.add(command)
    ada = stage.ada
    usage = "Usage: `!mute [x]`"

    assert await stage.use(ada, "mute", x="2h 30m") == "2:30:00"
    assert await stage.use(ada, "mute") == "0:00:00"
    assert await stage.use(ada, "mute", x="0m") == WRONG_TIME
    for text in ("2h30m", "2h 30m", '"2h 30m"', "“2H 30M”"):
        assert await stage.say(ada, f"!mute {text}") == ["2:30:00"]
    assert await stage.say(ada, "!mute") == ["0:00:00"]
    assert await stage.say(ada, "!mute 10") == [f"{WRONG_TIME} {usage}"]


async def test_a_time_between_two_others(stage) -> None:
    stage.registry.add(ShortMute())

    for text, answer in (
        ("119s", "`x` must be at least 2m."),
        ("2m", "0:02:00"),
        ("28d1s", "28 days, 0:00:01"),
        ("28d2s", "`x` can be at most 28d1s."),
    ):
        assert await stage.use(stage.ada, "mute", x=text) == answer
    assert await stage.say(stage.ada, "!mute") == [
        "`x` is missing. Usage: `!mute <x>`"
    ]


class ColorOption(options.Option[str], frozen=True, kw_only=True):
    """An option of somebody else, with a rule that Discord never sees."""

    kind = models.OptionType.STRING
    wanted = "a color such as #ff0000"

    @override
    def from_json(self, value: object) -> str:
        return self.from_text(str(value))

    @override
    def from_text(self, text: str) -> str:
        if not text.startswith("#"):
            raise ValueError
        return text


class Paint(ShortMute):
    name = "paint"
    x = ColorOption()


@pytest.mark.parametrize(
    ("command", "wrong", "answer"),
    [
        (mute, "tomorrow", WRONG_TIME),
        (Mute(), "ten minutes", WRONG_TIME),
        (ShortMute(), "1m", "`x` must be at least 2m."),
        (ShortMute(), "60d", "`x` can be at most 28d1s."),
        (Paint(), "red", "`x` must be a color such as #ff0000."),
    ],
)
async def test_what_somebody_typed_never_blames_the_upload(
    stage, caplog, command, wrong, answer
) -> None:
    stage.registry.add(command)
    ada, name = stage.ada, command.name

    assert await stage.use(ada, name, x=wrong) == answer
    assert caplog.records == []
    # A number instead of a text is really an old form.
    raw = ada.use(name, x=wrong)
    raw["data"]["options"][0] |= {"type": 4, "value": 5}
    await stage.send(ada, raw)
    assert f"Discord has another form of /{name}" in caplog.text


@pytest.mark.parametrize(
    ("option", "value"),
    [
        (commands.string(min_length=3), "ab"),
        (commands.string(choices=["a", "b"]), "c"),
        (commands.integer(max_value=3), 4),
    ],
)
async def test_what_discord_checks_itself_still_blames_it(
    stage, caplog, option, value
) -> None:
    async def take(context: interactions.Context, x) -> None: ...

    stage.registry.add(commands.command("t", "T", options={"x": option})(take))
    await stage.upload()
    raw = stage.ada.use("t", x="abc" if isinstance(value, str) else 1)
    raw["data"]["options"][0]["value"] = value

    assert (await stage.send(stage.ada, raw)).startswith("`x` ")
    assert "Discord has another form of /t" in caplog.text


async def test_a_time_before_another_option_is_one_word(stage) -> None:
    @stage.registry.command()
    async def warn(
        context: interactions.Context, x: datetime.timedelta, why: str = ""
    ) -> None:
        """Warn somebody."""
        await context.respond(f"{x} {why}")

    assert await stage.say(stage.ada, "!warn 10m be nice") == [
        "0:10:00 be nice"
    ]
    assert await stage.say(stage.ada, '!warn "1h 5m" "be nice"') == [
        '1:05:00 "be nice"'
    ]


async def test_a_test_can_pass_a_time_or_a_text() -> None:
    for value in (10 * minutes, "10m"):
        (answer,) = await testing.run(mute, x=value)
        assert answer.content == "0:10:00"
    assert await testing.say("!mute 10m", Mute()) == ["0:10:00"]


async def test_a_test_can_choose_the_kind_of_a_channel() -> None:
    thread, voice = (
        models.Channel(id=models.Snowflake(5), type=kind)
        for kind in (Kind.ANNOUNCEMENT_THREAD, Kind.GUILD_VOICE)
    )

    (answer,) = await testing.run(ByObject(), x=thread)
    assert answer.content == "Fine"
    with pytest.raises(errors.BadValueError, match="one of these kinds"):
        await testing.run(ByObject(), x=voice)
    # In chat, it is always a text channel.
    assert await testing.say("!by_object 5", ByObject()) == ["Fine"]
