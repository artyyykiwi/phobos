"""A command suggests values, and knows who types."""

from collections.abc import AsyncIterator
import typing
from typing import Annotated, Any, Literal, override

import pytest

from commands import stages
from phobos import commands
from phobos import errors
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import shared
from phobos import testing

if typing.TYPE_CHECKING:
    # Python never runs this line, so the name does not exist.
    from phobos import intents as only_for_types

SONGS = ("thriller", "bad", "beat it")


@pytest.fixture
async def stage() -> AsyncIterator[stages.Stage]:
    async with stages.open_stage() as stage:
        yield stage


def make_play() -> commands.FunctionCommand:
    """Returns `/play <song> [volume] [size] [who]`."""

    @commands.command()
    async def play(
        context: interactions.Context,
        song: Annotated[str, "Which song"],
        volume: int = 50,
        size: Literal["small", "large"] = "small",
        who: commands.UserId | None = None,
        *,
        other: Annotated[str, commands.string(autocomplete=True)] = "",
    ) -> None:
        """Play a song."""
        await context.respond(song)

    return play


async def find(context: interactions.Context, text: str) -> list[str]:
    return [f"{song} for {context.user.id}" for song in SONGS if text in song]


async def test_a_function_for_one_option_gets_the_context(stage) -> None:
    play = make_play()
    stage.registry.add(play)
    stage.registry.shared.put(dict, {"loud": 100})

    # It also works after the command was added.
    assert play.suggests("song")(find) is find

    @play.suggests("volume")
    async def find_volume(
        context: interactions.Context,
        text: str,
        volumes: shared.Shared[dict],
    ) -> dict[str, int]:
        assert context.guild_id == stages.SERVER
        return volumes

    @play.suggests
    async def find_other(option: str, text: str) -> list[str]:
        return [f"{option} {text}"]

    (model,) = stage.registry.payload()
    assert {each.name: each.autocomplete for each in model.options} == {
        "song": True,
        "volume": True,
        "size": False,
        "who": False,
        "other": True,
    }
    assert model.options[0].description == "Which song"
    assert stage.registry.list_missing() == []
    ada = stage.ada
    assert await stage.suggest(ada, "play", "song", "b") == [
        f"bad for {ada.id}",
        f"beat it for {ada.id}",
    ]
    assert await stage.suggest(ada, "play", "volume", "l") == ["loud"]
    assert await stage.suggest(ada, "play", "other", "x") == ["other x"]
    # In chat, nothing is suggested, and everything works.
    assert await stage.say(ada, "!play bad") == ["bad"]


class Play(commands.Command):
    name = "play"
    description = "Play a song"
    artist = commands.string("Who sings", default="anybody")
    song = commands.string("What", autocomplete=True)

    @override
    async def suggest_for(
        self, context: interactions.Context, option: str, text: str
    ) -> list[str]:
        return [f"{option} {text} {self.artist} {context.user.id}"]

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(self.song)


class OldPlay(Play):
    """Overrides both, and passes one option on."""

    @override
    async def suggest(self, option: str, text: str) -> list[str]:
        return [f"old {text}"]

    @override
    async def suggest_for(
        self, context: interactions.Context, option: str, text: str
    ) -> list[str]:
        new = await super().suggest_for(context, option, text)
        old = await commands.Command.suggest_for(self, context, option, text)
        return [*new, *old]


async def test_a_class_gets_the_context_too(stage) -> None:
    stage.registry.add(Play())
    ada = stage.ada

    assert stage.registry.list_missing() == []
    assert await stage.suggest(ada, "play", "song", "x", artist="Abba") == [
        f"song x Abba {ada.id}"
    ]

    stage.registry = commands.CommandRegistry(stage.rest)
    stage.registry.add(OldPlay())
    assert await stage.suggest(ada, "play", "song", "x") == [
        f"song x anybody {ada.id}",
        "old x",
    ]


async def test_two_people_who_type_at_once_never_share_a_context(
    stage,
) -> None:
    command = Play()
    stage.registry.add(command)
    await stage.upload()

    first = await stage.suggest(stage.ada, "play", "song", "a")
    second = await stage.suggest(stage.boss, "play", "song", "a")

    assert first == [f"song a anybody {stage.ada.id}"]
    assert second == [f"song a anybody {stage.boss.id}"]
    # The shared object has kept nobody.
    assert "_typing" not in vars(command)


@pytest.mark.parametrize(
    "act", ["respond", "update", "delete", "open_form", "explain"]
)
async def test_nothing_can_be_sent_while_somebody_types(
    stage, caplog, act
) -> None:
    play = make_play()
    stage.registry.add(play)

    @play.suggests("song")
    async def send(context: interactions.Context, text: str) -> list[str]:
        form = interactions.FormPayload(
            custom_id="x", title="x", components=()
        )
        given = {"open_form": [form], "delete": []}.get(act, ["Hi"])
        await getattr(context, act)(*given)
        return ["never"]

    assert await stage.suggest(stage.ada, "play", "song", "my secret") == []

    assert "The suggestions of /play failed" in caplog.text
    assert (
        "Nobody can get an answer while they still type. Return the values "
        "to suggest, and answer in the command itself."
    ) in caplog.text
    assert "my secret" not in caplog.text
    # Only the empty list went to Discord.
    assert [each["type"] for each in stage.discord.answers.values()] == [8]
    assert stage.discord.public == []


async def test_only_people_who_may_use_it_get_suggestions(stage) -> None:
    async def polite(context: interactions.Context) -> None:
        if context.user.id != stage.boss.id:
            raise errors.CheckFailedError("No.")

    for name, settings in {
        "one": {"needs": permissions.Permissions.BAN_MEMBERS},
        "two": {"checks": [polite]},
    }.items():

        async def play(context: interactions.Context, song: str) -> None:
            """Play a song."""

        command = commands.FunctionCommand(play, name, **settings)
        command.suggests("song")(find)
        stage.registry.add(command)
        assert await stage.suggest(stage.ada, name, "song", "bad") == []
        assert await stage.suggest(stage.boss, name, "song", "bad") == [
            f"bad for {stage.boss.id}"
        ]


async def test_a_whole_object_is_not_there_while_somebody_types(
    stage,
) -> None:
    class Show(commands.Command):
        name = "show"
        description = "Show something"
        role = commands.whole_role("Which", default=None)
        where = commands.channel(
            "Where",
            default=None,
            channel_types=[models.ChannelType.GUILD_TEXT],
        )
        text = commands.string("What", autocomplete=True)

        @override
        async def suggest(self, option: str, text: str) -> list[str]:
            return [f"{self.role} {self.where}"]

        @override
        async def run(self, context: interactions.Context) -> None: ...

    stage.registry.add(Show())

    # Discord does not send the objects then, so the default counts.
    assert await stage.suggest(
        stage.ada, "show", "text", "x", role="7", where="8"
    ) == ["None None"]


# Mistakes.


def suggest_for_nothing(play: commands.FunctionCommand) -> None:
    play.suggests("songs")(find)


def suggest_for_a_person(play: commands.FunctionCommand) -> None:
    play.suggests("who")(find)


def suggest_with_choices(play: commands.FunctionCommand) -> None:
    play.suggests("size")(find)


def suggest_twice(play: commands.FunctionCommand) -> None:
    play.suggests("song")(find)
    play.suggests("song")(find)


def suggest_without_a_text(play: commands.FunctionCommand) -> None:
    async def alone(context: interactions.Context) -> list[str]: ...

    play.suggests("song")(alone)


def suggest_with_a_number(play: commands.FunctionCommand) -> None:
    async def by_number(
        context: interactions.Context, text: int
    ) -> list[str]: ...

    play.suggests("song")(by_number)


def suggest_the_old_way(play: commands.FunctionCommand) -> None:
    async def old(option: str, text: str) -> list[str]: ...

    play.suggests("song")(old)


def suggest_the_new_way(play: commands.FunctionCommand) -> None:
    play.suggests(find)


def suggest_when_all_have_one(play: commands.FunctionCommand) -> None:
    async def old(option: str, text: str) -> list[str]: ...

    play.suggests("other")(find)
    play.suggests(old)


@pytest.mark.parametrize(
    ("make", "error", "text"),
    [
        (
            suggest_for_nothing,
            errors.CommandError,
            r"^play has no option 'songs'\. Did you mean song\?",
        ),
        (suggest_for_a_person, errors.CommandError, "only for text and for n"),
        (suggest_with_choices, errors.CommandError, "'size' has choices"),
        (suggest_twice, errors.CommandError, "two functions .*'song'"),
        (suggest_without_a_text, errors.SignatureError, "alone: .*2 param"),
        (suggest_with_a_number, errors.SignatureError, "by_number .*str"),
        (
            suggest_the_old_way,
            errors.SignatureError,
            "old: its first parameter is the context",
        ),
        (
            suggest_the_new_way,
            errors.SignatureError,
            r'^find: its first .*the option.*@play\.suggests\("other"\)',
        ),
        (
            suggest_when_all_have_one,
            errors.CommandError,
            r"nothing to suggest values for.*suggests\(",
        ),
    ],
)
def test_a_wrong_use_of_suggests_is_loud(make, error, text) -> None:
    play = make_play()
    before = play.options["song"]

    with pytest.raises(error, match=text):
        make(play)
    if make is not suggest_twice:
        assert play.options["song"] == before


def test_types_that_are_hidden_or_missing_do_not_disturb() -> None:
    async def hidden(context: "only_for_types.X", text: str) -> list[str]: ...
    async def untyped(context, text) -> list[str]: ...
    async def anything(context: Any, text: str) -> list[str]: ...
    async def literal(option: Literal["other"], text: str) -> list[str]: ...

    for function in (hidden, untyped, anything):
        make_play().suggests("song")(function)
    for function in (untyped, anything, literal):
        make_play().suggests(function)
    with pytest.raises(errors.SignatureError, match="hidden: its first"):
        make_play().suggests(hidden)


def test_suggest_for_without_an_option_that_asks_is_refused() -> None:
    class Forgot(Play):
        song = commands.string("What")

    registry = commands.CommandRegistry(testing.FakeRESTClient())
    with pytest.raises(
        errors.CommandError, match=r"Forgot: nobody .*autocomplete=True"
    ):
        registry.add(Forgot())


def test_suggest_for_must_fit_and_wait() -> None:
    class Short(Play):
        async def suggest_for(self, context, option) -> list[str]: ...

    class Plain(Play):
        def suggest_for(self, context, option, text) -> list[str]: ...

    registry = commands.CommandRegistry(testing.FakeRESTClient())
    for kind, text in (
        (Short, r"Short\.suggest_for: it takes too few"),
        (Plain, r"Plain\.suggest_for: write it with async def"),
    ):
        with pytest.raises(errors.CommandError, match=text):
            registry.add(kind())


def test_an_option_that_nobody_serves_is_missing() -> None:
    play = make_play()
    play.suggests("song")(find)
    registry = commands.CommandRegistry(testing.FakeRESTClient())
    registry.add(play)

    (sentence,) = registry.list_missing()
    assert "autocomplete=True for 'other', but nobody suggests" in sentence


def test_what_a_suggestion_needs_is_known_before_the_bot_connects() -> None:
    play = make_play()
    registry = commands.CommandRegistry(testing.FakeRESTClient())
    registry.add(play)

    @play.suggests("song")
    async def find_shared(
        context: interactions.Context,
        text: str,
        database: shared.Shared[dict],
    ) -> list[str]:
        return []

    @play.suggests
    async def find_other(
        option: str, text: str, prices: shared.Shared[list]
    ) -> list[str]:
        return []

    missing = " ".join(registry.list_missing())
    assert "'database', but no dict was shared" in missing
    assert "'prices', but no list was shared" in missing
