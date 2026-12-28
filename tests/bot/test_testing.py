"""People can test their commands without any network."""

import asyncio
import socket
from typing import Annotated, override

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import permissions
from phobos import shared
from phobos import testing


@pytest.fixture(autouse=True)
async def no_network(monkeypatch) -> None:
    """Refuses every connection.

    On Windows the event loop needs one for itself. But it runs already,
    because this function is async.
    """

    def refuse(*values) -> None:
        raise AssertionError(f"Something wants to connect to {values[-1]}")

    loop = type(asyncio.get_running_loop())
    monkeypatch.setattr(loop, "sock_connect", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)


async def test_no_test_here_can_use_the_network() -> None:
    with pytest.raises(AssertionError, match="wants to connect"):
        await asyncio.open_connection("127.0.0.1", 9)
    with (
        socket.socket() as line,
        pytest.raises(AssertionError, match="wants to connect"),
    ):
        line.connect(("127.0.0.1", 9))


@commands.command()
async def add(context: interactions.Context, a: int, b: int) -> None:
    """Add two numbers."""
    await context.respond(str(a + b))


class Roll(commands.Command):
    name = "roll"
    description = "Roll a die"
    aliases = ("r",)
    ephemeral = True
    sides = commands.integer("How many sides", default=6, min_value=2)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"1 of {self.sides}")


@commands.command(checks=[hooks.Needs(permissions.Permissions.BAN_MEMBERS)])
async def clean(context: interactions.Context, member: commands.UserId):
    """Clean up after somebody."""
    await context.respond(f"Cleaned up after {member}")


async def test_the_examples_from_the_docs() -> None:
    answers = await testing.run(add, a=2, b=3)

    assert answers[0].content == "5"
    assert await testing.say("!add 2 3", add) == ["5"]


async def test_wrong_input_in_chat_is_explained_as_people_read_it() -> None:
    assert await testing.say("!add 2 x", add) == [
        "`b` must be a whole number. Usage: `!add <a> <b>`"
    ]
    assert await testing.say("!add 2", add) == [
        "`b` is missing. Usage: `!add <a> <b>`"
    ]


async def test_a_command_class_works_the_same_way() -> None:
    (answer,) = await testing.run(Roll(), sides=20)

    assert answer.content == "1 of 20"
    assert answer.is_private
    assert await testing.say("!r", Roll(), add) == ["1 of 6"]


async def test_a_message_that_names_no_command_gets_no_answer() -> None:
    assert await testing.say("hello", add) == []
    assert await testing.say("!unknown", add) == []


async def test_a_check_asks_what_the_person_may_do() -> None:
    moderator = testing.FakeContext(
        allowed=permissions.Permissions.BAN_MEMBERS
    )

    (allowed,) = await testing.run(clean, moderator, member="123")
    (refused,) = await testing.run(clean, member="123")

    assert allowed.content == "Cleaned up after 123"
    assert "Ban Members" in refused.content
    assert refused.is_private


async def test_hooks_run_too() -> None:
    order = []

    @hooks.hook
    async def noted(context):
        order.append("before")
        yield
        order.append("after")

    @commands.command(hooks=[noted])
    async def work(context: interactions.Context) -> None:
        """Work."""
        order.append("work")

    assert await testing.run(work) == []
    assert order == ["before", "work", "after"]


@pytest.mark.parametrize(
    ("options", "words"),
    [
        ({"a": 1}, "add needs 'b'"),
        ({"a": 1, "b": 2, "bb": 3}, "no option 'bb'"),
        ({"a": 1, "b": "two"}, "whole number"),
    ],
)
async def test_options_that_discord_would_never_send_are_an_error(
    options, words
) -> None:
    with pytest.raises(errors.BadValueError, match=words):
        await testing.run(add, **options)


async def test_an_error_that_nobody_handles_reaches_the_test(caplog) -> None:
    @commands.command()
    async def fail(context: interactions.Context) -> None:
        """Fail."""
        raise LookupError("no such song")

    with pytest.raises(LookupError, match="no such song"):
        await testing.run(fail)
    with pytest.raises(LookupError, match="no such song"):
        await testing.say("!fail", fail)

    @fail.handles_errors
    async def sorry(context: interactions.Context, error: Exception) -> None:
        await context.respond(f"Sorry, {error}")

    assert await testing.say("!fail", fail) == ["Sorry, no such song"]


class Database:
    """A shared value."""

    name = "test.db"


@commands.command()
async def show(
    context: interactions.Context, db: shared.Shared[Database]
) -> None:
    """Show the name."""
    await context.respond(db.name)


async def test_the_context_brings_the_shared_values() -> None:
    context = testing.FakeContext(shared={Database: Database()})
    group = commands.Group("db", "The database", [show])

    assert (await testing.run(show, context))[0].content == "test.db"
    assert await testing.say("!db show", group, context=context) == ["test.db"]
    with pytest.raises(errors.NotSharedError, match=r"FakeContext\(shared="):
        await testing.run(show)


async def test_only_a_missing_value_is_a_not_shared_error() -> None:
    song = commands.string("Which", autocomplete=True)

    @commands.command(options={"song": song})
    async def play(context, song, db: shared.Shared[Database]) -> None:
        """Play a song."""

    empty = commands.Group("music", "Music")
    # The value is there, and it could not help here anyway.
    context = testing.FakeContext(shared={Database: Database()})

    for ada in (context, None):
        with pytest.raises(errors.CommandError) as caught:
            await testing.run(play, ada, song="x")
        assert "nobody suggests values" in str(caught.value)
        assert "FakeContext" not in str(caught.value)
        assert "Database" not in str(caught.value)
    with pytest.raises(errors.CommandError, match="group without commands"):
        await testing.say("!music", empty)

    @play.suggests
    async def find(option: str, text: str) -> list[str]:
        return []

    assert await testing.run(play, context, song="x") == []
    with pytest.raises(errors.NotSharedError, match="no Database was shared"):
        await testing.run(play, song="x")


async def test_run_uses_only_the_command_but_say_its_group_too() -> None:
    needs = hooks.Needs(permissions.Permissions.MANAGE_GUILD)
    admin = commands.Group("admin", "Look after us", checks=[needs])

    @admin.command()
    async def rename(context: interactions.Context, name: str) -> None:
        """Give the server another name."""
        await context.respond("renamed")

    (answer,) = await testing.run(rename, name="x")

    assert answer.content == "renamed"
    assert await testing.say("!admin rename x", admin) == [
        "You need these permissions: Manage Server."
    ]


async def test_a_channel_in_a_test_is_one_that_the_person_sees() -> None:
    @commands.command()
    async def post(
        context: interactions.Context, where: commands.ChannelId, text: str
    ) -> None:
        """Write into a channel."""
        await context.respond(f"{where}: {text}")

    context = testing.FakeContext()
    direct = testing.FakeContext(guild_id=None)

    for place in ("<#7>", "7"):
        text = f"!post {place} hi"
        assert await testing.say(text, post, context=context) == ["7: hi"]
    assert context.rest.calls == []  # The command has asked nothing.
    # A direct message has no channels to choose from.
    (answer,) = await testing.say("!post 7 hi", post, context=direct)
    assert answer.startswith("`where` must be a channel of this server")


async def test_one_context_can_be_used_several_times() -> None:
    context = testing.FakeContext()

    first = await testing.run(add, context, a=1, b=1)
    second = await testing.run(add, context, a=2, b=2)

    assert [answer.content for answer in first] == ["2"]
    assert [answer.content for answer in second] == ["4"]
    assert context.answers is second


async def test_each_context_is_a_new_person_for_a_cooldown() -> None:
    @commands.command(checks=[commands.Cooldown(1, seconds=60)])
    async def rare(context: interactions.Context) -> None:
        """Answer once a minute."""
        await context.respond("yes")

    async def use(context: testing.FakeContext | None = None) -> str:
        (answer,) = await testing.run(rare, context)
        return answer.content

    same = testing.FakeContext()

    assert [await use(), await use()] == ["yes", "yes"]
    assert await testing.say("!rare", rare) == ["yes"]
    assert await use(same) == "yes"
    assert "Try again" in await use(same)


@pytest.mark.parametrize("wrong", [Roll, commands.Group("some", "Some", [])])
async def test_run_says_what_it_takes(wrong) -> None:
    with pytest.raises(errors.CommandError, match=r"such as Roll\(\)"):
        await testing.run(wrong)


async def test_an_update_changes_the_first_answer() -> None:
    @commands.command()
    async def count(context: interactions.Context) -> None:
        """Count."""
        await context.respond("1", private=True)
        await context.respond("ready")
        await context.update("2")

    @commands.command()
    async def only(context: interactions.Context) -> None:
        """Update at once."""
        await context.update("1")

    assert await testing.run(count) == [
        testing.Answer(message=layouts.Message(content="2"), is_private=True),
        testing.Answer(message=layouts.Message(content="ready")),
    ]
    assert await testing.say("!only", only) == ["1"]


async def test_an_answer_shows_all_its_parts() -> None:
    card = layouts.Embed("Six")
    again = models.Button(custom_id="again", label="Again")

    @commands.command()
    async def roll(context: interactions.Context) -> None:
        """Roll."""
        await context.respond("Ready", embeds=[card], components=[again])
        await context.respond(card, silent=True)

    first, second = await testing.run(roll)

    assert first.content == "Ready"
    assert first.message.embeds == (card,)
    assert first.message.components == (layouts.row(again),)
    assert second.message == layouts.Message(embeds=[card], silent=True)


@pytest.mark.parametrize(
    ("has_answer", "part", "problem"),
    [
        (False, {"silent": True}, "silent: only"),
        (True, {"silent": True}, "silent: only"),
        (True, {"poll": layouts.Poll("Why?", ["So"])}, "poll: an old"),
    ],
)
async def test_an_update_has_the_limits_of_an_edit(
    has_answer, part, problem
) -> None:
    @commands.command()
    async def correct(context: interactions.Context) -> None:
        """Change it."""
        if has_answer:
            await context.respond("1")
        await context.update("2", **part)

    with pytest.raises(errors.InvalidMessageError, match=problem):
        await testing.run(correct)


async def test_a_message_that_discord_would_refuse_is_an_error() -> None:
    @commands.command()
    async def talk(context: interactions.Context) -> None:
        """Talk."""
        await context.respond("a" * 2001)

    @commands.command()
    async def correct(context: interactions.Context) -> None:
        """Change too much."""
        await context.respond("short")
        await context.update("a" * 2001)

    for command in (talk, correct):
        with pytest.raises(errors.InvalidMessageError):
            await testing.run(command)


@components.form(
    "note",
    "Note",
    components.Empty,
    fields={"text": components.TextField("?")},
)
async def note(
    context: interactions.Context, state: components.Empty, text: str
) -> None: ...


async def test_a_form_opens_in_a_slash_command_but_not_in_chat() -> None:
    @commands.command()
    async def write(context: interactions.Context, late: bool = False) -> None:
        """Open a form."""
        if late:
            await context.respond("first")
        await context.open_form(note.build(components.Empty()))

    @commands.command()
    async def twice(context: interactions.Context) -> None:
        """Open two forms."""
        for _ in range(2):
            await context.open_form(note.build(components.Empty()))

    context = testing.FakeContext()

    for _ in range(2):
        assert await testing.run(write, context) == []
        assert context.form == note.build(components.Empty())
    with pytest.raises(errors.ComponentError, match="answer already"):
        await testing.run(twice)
    with pytest.raises(errors.ComponentError, match="answer already"):
        await testing.run(write, context, late=True)
    (answer,) = await testing.say("!write", write, context=context)
    assert "use the slash command" in answer
    assert context.form is None


async def test_a_file_is_an_attachment() -> None:
    @commands.command()
    async def weigh(
        context: interactions.Context,
        file: Annotated[models.Attachment, commands.attachment("Which")],
    ) -> None:
        """Weigh a file."""
        await context.respond(file.filename)

    file = models.Attachment(id=models.Snowflake(1), filename="cat.png")

    assert (await testing.run(weigh, file=file))[0].content == "cat.png"


async def test_a_message_reaches_the_handlers_of_a_dispatcher() -> None:
    dispatcher = listeners.Dispatcher()
    heard = []
    places = []

    @dispatcher.listen()
    async def greet(event: events.MessageCreate) -> None:
        heard.append((event.content, event.author.username))
        places.append((event.guild_id, event.channel_id))

    eve = models.User(id=models.Snowflake(7), username="eve")
    direct = testing.FakeContext(user=eve, guild_id=None, channel_id=8)
    dispatcher.dispatch(testing.message("hi"))
    dispatcher.dispatch(testing.message("hello", direct))
    await dispatcher.finish()

    assert heard == [("hi", "ada"), ("hello", "eve")]
    assert places == [(2, 3), (None, 8)]
    assert testing.message("hi") != testing.message("hi")
