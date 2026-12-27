"""The registry finds commands, runs them, and lets go of them."""

import asyncio
import contextlib
import json
from typing import Annotated, Any, override

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import shared


class Calls:
    """Writes down the answers instead of sending them."""

    def __init__(self) -> None:
        self.answers: list[Any] = []

    async def create_answer(
        self, interaction_id, token, kind, data=None, *, private=False
    ) -> None:
        self.answers.append(data)

    async def edit_answer(self, application_id, token, message) -> None:
        self.answers.append(message)

    async def delete_answer(self, application_id, token) -> None: ...

    async def send_follow_up(
        self, application_id, token, message, *, private=False
    ) -> None:
        self.answers.append(message)


class ChatContext(interactions.Context):
    """The context of an ordinary message, as chat commands need it."""

    def __init__(self, guild: int | None = 2) -> None:
        super().__init__(
            user=models.User(id=models.Snowflake(1)),
            guild_id=None if guild is None else models.Snowflake(guild),
        )
        self.replies: list[str] = []

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self.replies.append(message.content)

    @override
    async def change(self, message: layouts.Message) -> None: ...

    @override
    async def fetch_permissions(self) -> permissions.Permissions:
        return permissions.Permissions(0)


@pytest.fixture
def calls() -> Calls:
    return Calls()


@pytest.fixture
def registry(calls) -> commands.CommandRegistry:
    return commands.CommandRegistry(calls)


class Play(commands.Command):
    """Has an alias."""

    name = "play"
    description = "Play a song"
    aliases = ("p", "sing")
    song = commands.string("What")
    volume = commands.integer("How loud", default=5)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.song} at {self.volume}")


def used(name: str, **more: object) -> events.InteractionCreate:
    """Returns the event of a slash command without options."""
    raw = {
        "id": "1",
        "application_id": "2",
        "type": 2,
        "token": "secret",
        "data": {"id": "3", "name": name, "type": 1},
        "guild_id": "20",
        "member": {"user": {"id": "4", "username": "ada"}},
        **more,
    }
    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    assert isinstance(event, events.InteractionCreate)
    return event


# Words from a chat message.


@pytest.mark.parametrize(
    ("words", "path"),
    [
        (["play", "thriller"], ("play",)),
        (["p"], ("play",)),
        (["sing"], ("play",)),
        (["music", "play", "thriller"], ("music", "play")),
        (["music", "p"], ("music", "play")),
        (["music", "more", "sing", "x"], ("music", "more", "play")),
        (["music"], None),
        (["music", "thriller"], None),
        (["thriller"], None),
        ([], None),
    ],
)
def test_words_find_a_command_through_aliases_and_groups(
    registry, words, path
) -> None:
    more = commands.Group("more", "More music", [Play()])
    registry.add(commands.Group("music", "Music", [Play(), more]))
    registry.add(Play())

    found = registry.find(words)

    assert (found and found.path) == path


@pytest.mark.parametrize(
    ("words", "path", "names"),
    [
        (["music"], ("music",), ("play", "more")),
        (["music", "thriller"], ("music",), ("play", "more")),
        (["music", "more"], ("music", "more"), ("hum",)),
        (["music", "more", "x", "y"], ("music", "more"), ("hum",)),
        (["music", "slash"], ("music",), ("play", "more")),
        (["slash"], None, None),
        (["play"], None, None),
        (["thriller"], None, None),
        ([], None, None),
    ],
)
def test_a_group_knows_what_can_follow_in_chat(
    registry, words, path, names
) -> None:
    async def hum(context: interactions.Context) -> None:
        """Hum."""

    only_slash = commands.Group(
        "slash", "Not for chat", [commands.command(chat=False)(hum)]
    )
    more = commands.Group("more", "More", [commands.command()(hum)])
    registry.add(commands.Group("music", "Music", [Play(), more, only_slash]))
    registry.add(Play())

    found = registry.find_group(words)

    assert (found and found.path) == path
    assert (found and found.names) == names


async def test_chat_runs_a_command_with_its_own_values_and_context(
    registry,
) -> None:
    registry.add(Play())
    found = registry.find(["p", "thriller"])
    assert found is not None
    assert found.command.options.keys() == {"song", "volume"}
    context = ChatContext()

    await registry.run(found, context, {"song": "thriller"})
    await registry.run(found, context, {"song": "bad", "volume": 9})

    assert context.replies == ["thriller at 5", "bad at 9"]


async def test_a_missing_value_is_an_error_and_never_an_option_object(
    registry, caplog
) -> None:
    @registry.command()
    async def hum(context: interactions.Context, song: str) -> None:
        """Hum."""
        await context.respond(song)

    registry.add(Play())
    for word in ("play", "hum"):
        context = ChatContext()
        await registry.run(registry.find([word]), context, {})
        assert context.replies == ["Something went wrong."]
    kinds = [record.exc_info[0] for record in caplog.records]
    assert kinds == [errors.NoValueError] * 2


def test_slash_and_chat_can_be_turned_off(registry) -> None:
    @registry.command("one", "Only slash", chat=False)
    async def one(context: interactions.Context) -> None: ...

    @registry.command("two", "Only chat", slash=False)
    async def two(context: interactions.Context) -> None: ...

    group = commands.Group("three", "Only chat too")
    registry.add(group)
    group.add(two)

    assert [model.name for model in registry.payload()] == ["one"]
    assert registry.find(["one"]) is None
    assert registry.find(["two"]) is not None
    assert registry.find(["three", "two"]) is not None


async def test_an_interaction_never_runs_a_command_that_is_only_for_chat(
    registry, calls
) -> None:
    ran = []

    @registry.command("two", "Only chat", slash=False)
    async def two(context: interactions.Context) -> None:
        ran.append(context)

    await registry.handle(used("two"))
    # Discord always says what kind of command it is. If it ever does
    # not, this must not look like a chat message.
    await registry.handle(used("two", data={"id": "3", "name": "two"}))

    assert ran == []
    assert len(calls.answers) == 2


def test_a_command_inherits_options_and_can_drop_or_replace_one() -> None:
    class Loud(Play):
        song = commands.string("Which")
        volume = 11
        speed = commands.number("How fast")

    assert list(Play.options) == ["song", "volume"]
    assert list(Loud.options) == ["song", "speed"]
    assert Loud.options["song"].description == "Which"
    assert Loud().volume == 11


# The commands of one plugin.


async def test_a_removed_command_is_gone_but_a_running_one_finishes(
    registry, calls
) -> None:
    started, may_end = asyncio.Event(), asyncio.Event()

    async def slow(context: interactions.Context) -> None:
        """Take your time."""
        started.set()
        await may_end.wait()
        await context.respond("Finished")

    remove = registry.add(commands.command(aliases=["s"])(slow))
    task = asyncio.create_task(registry.handle(used("slow")))
    async with asyncio.timeout(5):
        await started.wait()
    remove()
    may_end.set()
    await task

    assert calls.answers[0].content == "Finished"
    assert registry.payload() == []
    assert registry.find(["s"]) is None
    # Another command can take the name, and the old remover is harmless.
    registry.add(commands.command(aliases=["s"])(slow))
    remove()
    assert len(registry.payload()) == 1
    assert registry.find(["s"]) is not None


def test_a_group_can_hold_groups_again_after_it_was_taken_out() -> None:
    first = commands.Group("first", "First", [Play()])
    second = commands.Group("second", "Second")
    middle = commands.Group("middle", "Middle")
    inner = commands.Group("inner", "Inner")

    take_out_of_first = first.add(middle)
    take_out_of_second = second.add(middle)
    take_out_of_second()
    with pytest.raises(errors.CommandError, match="one group too deep"):
        middle.add(inner)  # It is still in the first one.
    take_out_of_first()
    middle.add(inner)

    assert middle.has_groups()


async def test_a_plugin_that_is_off_in_one_server_refuses_there(
    registry, calls
) -> None:
    log: list[str] = []

    @hooks.hook
    async def note(context: interactions.Context):
        log.append("plugin")
        yield

    @commands.command()
    async def ping(context: interactions.Context) -> None:
        """Answer."""
        await context.respond("Pong")

    group = commands.Group("tools", "Tools", [ping])
    registry.add(group, hooks=[note], is_enabled={20: False, 21: True}.get)

    answers = {}
    open_in = []
    for guild in (20, 21, None):
        context = ChatContext(guild)
        await registry.run(registry.find(["tools", "ping"]), context, {})
        answers[guild] = context.replies
        with contextlib.suppress(errors.CheckFailedError):
            registry.find_group(["tools"]).check_server(ChatContext(guild))
            open_in.append(guild)
    assert answers == {
        20: ["This is turned off in this server."],
        21: ["Pong"],
        None: ["Pong"],
    }
    assert open_in == [21, None]
    assert log == ["plugin", "plugin"]  # Nothing of it runs in server 20.


class Notes(list[str]):
    """A tracker that writes everything down. It starts empty."""

    @contextlib.asynccontextmanager
    async def note(self, name: str):
        self.append(f"{name} starts")
        try:
            yield
        finally:
            self.append(f"{name} ends")

    def track(self, context: interactions.Context):
        return self.note("work")

    def hold(self):
        return self.note("use")


@pytest.mark.parametrize("way", ["command", "button"])
async def test_a_tracker_hears_about_the_work_and_the_whole_use(
    calls, way
) -> None:
    notes = Notes()

    @commands.command()
    async def play(context: interactions.Context) -> None:
        """Fail."""
        raise LookupError("here")

    @components.button("play", "Play", components.Empty)
    async def again(
        context: interactions.Context, state: components.Empty
    ) -> None:
        raise LookupError("here")

    async def report(context: interactions.Context, error: Exception) -> None:
        notes.append("error function")

    custom_id = again.build(components.Empty()).custom_id
    click = {"custom_id": custom_id, "component_type": 2}
    make, thing, event = {
        "command": (commands.CommandRegistry, play, used("play")),
        "button": (
            components.ComponentRegistry,
            again,
            used("", type=3, data=click),
        ),
    }[way]
    thing.handles_errors(report)
    registry = make(calls, hooks=[lambda _: notes.note("bot")])
    registry.add(thing, hooks=[lambda _: notes.note("plugin")], tracker=notes)

    await registry.handle(event)

    assert notes == [
        *("use starts", "bot starts", "work starts", "plugin starts"),
        *("plugin ends", "work ends", "bot ends"),
        *("error function", "use ends"),
    ]


async def test_a_tracker_hears_about_suggestions(registry, calls) -> None:
    notes = Notes()

    @commands.command()
    async def find(
        context: interactions.Context,
        name: Annotated[str, commands.string("Who", autocomplete=True)],
    ) -> None:
        """Find a person."""

    @find.suggests
    async def suggest(option: str, text: str) -> list[str]:
        notes.append("suggests")
        return ["ada"]

    registry.add(commands.Group("people", "People", [find]), tracker=notes)
    option = {"name": "name", "type": 3, "value": "a", "focused": True}
    inner = {"name": "find", "type": 1, "options": [option]}
    data = {"id": "3", "name": "people", "type": 1, "options": [inner]}

    await registry.handle(used("", type=4, data=data))

    assert notes == ["work starts", "suggests", "work ends"]
    assert len(calls.answers) == 1


def test_a_decorator_returns_the_command(registry) -> None:
    @registry.command()
    async def ping(context: interactions.Context) -> None:
        """Answer."""

    assert isinstance(ping, commands.FunctionCommand)
    assert ping.name == "ping"
    assert registry.find(["ping"]).command is ping


# What is missing before the start.


def test_everything_that_is_missing_is_listed_with_its_command(
    registry,
) -> None:
    group = commands.Group("music", "Music")

    @group.command()
    async def play(
        context: interactions.Context,
        song: Annotated[str, commands.string("What", autocomplete=True)],
        player: shared.Shared[Calls],
    ) -> None:
        """Play a song."""

    @play.suggests
    async def find(
        option: str, text: str, songs: shared.Shared[dict]
    ) -> list[str]: ...

    @group.command()
    async def mix(
        context: interactions.Context,
        song: Annotated[str, commands.string("What", autocomplete=True)],
    ) -> None:
        """Mix two songs."""

    @play.handles_errors
    async def explain(
        context: interactions.Context,
        error: Exception,
        log: shared.Shared[list],
    ) -> None: ...

    @registry.message_command("Read it")
    async def read(
        context: interactions.Context,
        message: models.Message,
        voice: shared.Shared[bytes],
    ) -> None: ...

    @registry.handles_errors
    async def report(
        context: interactions.Context,
        error: Exception,
        reports: shared.Shared[set],
    ) -> None: ...

    registry.add(group)
    registry.add(commands.Group("empty", "Nothing yet"))

    assert registry.list_missing() == [
        "'Read it' wants 'voice', but no bytes was shared. "
        "Call share(bytes, ...) first.",
        "/music play wants 'player', but no Calls was shared. "
        "Call share(Calls, ...) first.",
        "/music play wants 'songs', but no dict was shared. "
        "Call share(dict, ...) first.",
        "/music play wants 'log', but no list was shared. "
        "Call share(list, ...) first.",
        "/music mix has autocomplete=True for 'song', but nobody suggests "
        "values. Override suggest, or mark a function with @mix.suggests.",
        "/empty is a group without commands. Add one to it.",
        "report wants 'reports', but no set was shared. "
        "Call share(set, ...) first.",
    ]


async def test_a_value_that_is_still_missing_is_an_error_when_used(
    registry, calls, caplog
) -> None:
    @registry.command()
    async def ping(
        context: interactions.Context, voice: shared.Shared[bytes]
    ) -> None:
        """Answer."""

    await registry.handle(used("ping"))

    assert calls.answers[0].content == "Something went wrong."
    assert "No bytes was shared" in caplog.text


async def test_registries_can_share_values_and_the_error_handler(
    calls,
) -> None:
    values = shared.Values()
    values.put(str, "Pong")
    supervisor = interactions.Supervisor()
    first = commands.CommandRegistry(
        calls, shared=values, supervisor=supervisor
    )
    second = commands.CommandRegistry(
        calls, shared=values, supervisor=supervisor
    )

    @first.handles_errors
    async def report(
        context: interactions.Context,
        error: Exception,
        text: shared.Shared[str],
    ) -> None:
        await context.respond(f"{text}: {error}")

    @second.command()
    async def ping(context: interactions.Context) -> None:
        """Answer."""
        raise LookupError("here")

    await second.handle(used("ping"))

    assert calls.answers[0].content == "Pong: here"


async def test_an_interaction_without_a_person_raises(registry) -> None:
    with pytest.raises(errors.DecodeError, match="names no person"):
        await registry.handle(used("ping", member=None))
