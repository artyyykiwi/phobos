"""People write commands into chat, and get what they meant."""

import asyncio
from collections.abc import AsyncIterator, Sequence
import json
import logging
from typing import Literal, override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import permissions
from phobos import restful

BOT = {"id": "1", "username": "phobos", "bot": True}
READY = {"user": BOT, "session_id": "one"}


def decode(name: str, raw: dict) -> events.Event:
    return events.decode(name, json.dumps(raw).encode())


class Room:
    """A channel with a bot, and Ada who writes to it."""

    def __init__(
        self, discord: fake_discord.FakeREST, rest: restful.RESTClient
    ) -> None:
        self.discord = discord
        self.rest = rest
        self.registry = commands.CommandRegistry(rest)
        self.reader = chat.ChatReader(self.registry, rest, prefix="!")
        self.ada = fake_discord.FakePerson(discord)

    async def connect(self) -> None:
        """Tells the bot who it is."""
        await self.reader.handle(decode("READY", READY))

    async def say(
        self,
        text: str,
        *,
        person: fake_discord.FakePerson | None = None,
        files: Sequence[str] = (),
    ) -> None:
        """Writes a message, and waits until the command in it ends."""
        message = (person or self.ada).write(text, files=files)
        await self.reader.handle(decode("MESSAGE_CREATE", message))

    def answers(self, channel: int = 5) -> list[str]:
        """Returns what the bot wrote."""
        return [
            message["content"]
            for message in self.discord.channels[channel]
            if message["author"]["id"] == BOT["id"]
        ]

    def private_answers(self) -> list[str]:
        """Returns the direct messages from the bot to Ada."""
        return self.answers(self.discord.direct.get(self.ada.id, -1))


@pytest.fixture
async def room() -> AsyncIterator[Room]:
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        room = Room(discord, rest)
        await room.connect()
        yield room


class Play(commands.Command):
    """The command of the design."""

    name = "play"
    description = "Play a song"
    aliases = ("p",)
    song = commands.string("What to play")
    volume = commands.integer("How loud", default=50, max_value=200)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.song} at {self.volume}")


class Say(commands.Command):
    """Repeats a text."""

    name = "say"
    description = "Say something"
    times = commands.integer("How often", min_value=1)
    text = commands.string("What to say", max_length=30)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.times}|{self.text}|")


@pytest.fixture
def play(room) -> None:
    room.registry.add(Play())
    room.registry.add(Say())
    room.registry.add(commands.Group("music", "Music", [Play()]))


# What people write, and what the command gets.


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("!play thriller", "thriller at 50"),
        ('!play "bohemian rhapsody" 50', "bohemian rhapsody at 50"),
        ("!say 3 don't stop me", "3|don't stop me|"),
        ("!p thriller", "thriller at 50"),
        ("!music play thriller", "thriller at 50"),
        ("<@1> play thriller", "thriller at 50"),
        ("!play", "`song` is missing. Usage: `!play <song> [volume]`"),
        (
            "!play x 999",
            "`volume` can be at most 200. Usage: `!play <song> [volume]`",
        ),
    ],
)
async def test_what_someone_writes_and_what_they_get(
    room, play, text, answer
) -> None:
    await room.say(text)

    assert room.answers() == [answer]


# Words and quotes.


async def test_only_double_quotes_group_words(room, play) -> None:
    await room.say("!say 3 don't stop me")
    await room.say("!play 'bohemian rhapsody'")

    first, second = room.answers()
    assert first == "3|don't stop me|"
    assert second.startswith("`volume` must be a whole number.")


@pytest.mark.parametrize(
    "text",
    [
        "a  b   c",
        "one\ntwo\n\n  three",
        "one\n",
        '"to be" or not',
        '"to be or not"',
        'she said "hi',
        r"C:\new \"x\"",
        "“curly”",
    ],
)
async def test_the_last_text_is_exactly_what_was_written(room, text) -> None:
    got = []

    @room.registry.command()
    async def note(context: interactions.Context, day: int, text: str) -> None:
        """Keep a note."""
        got.append(text)

    await room.say(f"!note 3 {text}")
    await room.say(f"!note   3\n\n{text}")

    assert got == [text, text]


@pytest.mark.parametrize(
    ("written", "song"),
    [
        ('"bohemian rhapsody"', "bohemian rhapsody"),
        ('"  two  spaces "', "  two  spaces "),
        ('"line\nbreak"', "line\nbreak"),
        # Phones write these by themselves.
        ("“bohemian rhapsody”", "bohemian rhapsody"),
        ("„bohemian rhapsody“", "bohemian rhapsody"),
        ('“bohemian rhapsody"', "bohemian rhapsody"),
        # A quote in the middle of a word is an ordinary character.
        ('5"', '5"'),
        ('rock"n"roll', 'rock"n"roll'),
        ('"rock"n"roll"', 'rock"n"roll'),
        # A backslash is ordinary too.
        ("C:\\new\\songs", "C:\\new\\songs"),
        ('"C:\\my songs\\"', "C:\\my songs\\"),
        ("'single'", "'single'"),
    ],
)
async def test_quotes_around_words_go_away_and_nothing_else(
    room, play, written, song
) -> None:
    await room.say(f"!play {written} 7")

    assert room.answers() == [f"{song} at 7"]


@pytest.mark.parametrize(
    "written", ['"bohemian rhapsody 7', '" 7', '"bohemian"rhapsody 7']
)
async def test_a_quote_without_its_partner_is_no_silent_guess(
    room, play, written
) -> None:
    await room.say(f"!play {written}")

    assert room.answers() == [
        "`song` starts with a quote, but it does not end with one. "
        "Usage: `!play <song> [volume]`"
    ]


async def test_an_empty_pair_of_quotes_leaves_an_option_out(
    room, play
) -> None:
    @room.registry.command()
    async def add(
        context: interactions.Context,
        name: str,
        colour: str = "blue",
        note: str = "nothing",
    ) -> None:
        """Add something."""
        await context.respond(f"{name}, {colour}, {note}")

    await room.say('!add car "" for sale')
    await room.say('!add car red ""')
    await room.say('!play ""')

    assert room.answers() == [
        "car, blue, for sale",
        "car, red, nothing",
        "`song` is missing. Usage: `!play <song> [volume]`",
    ]


async def test_too_many_words_are_not_ignored(room, play) -> None:
    await room.say("!play bohemian 7 rhapsody")

    assert room.answers() == [
        "There are too many words. Usage: `!play <song> [volume]`"
    ]


async def test_values_come_in_the_order_that_discord_shows(room) -> None:
    class Ban(commands.Command):
        name = "ban"
        description = "Ban someone"
        days = commands.integer("How long", default=1)
        member = commands.user("Who")

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(f"{self.member} for {self.days}")

    room.registry.add(Ban())

    await room.say("!ban <@77> 3")
    await room.say("!ban <@77>")
    await room.say("!ban")

    assert [option.name for option in room.registry.payload()[0].options] == [
        "member",
        "days",
    ]
    assert room.answers() == [
        "77 for 3",
        "77 for 1",
        "`member` is missing. Usage: `!ban <member> [days]`",
    ]


# Limits and kinds of values.


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("!say 0 hello", "`times` must be at least 1."),
        ("!say x hello", "`times` must be a whole number."),
        ("!say 3", "`text` is missing."),
        (
            "!say 3 " + "x" * 31,
            "`text` can have at most 30 characters.",
        ),
    ],
)
async def test_smallest_largest_and_length_apply(
    room, play, text, problem
) -> None:
    await room.say(text)

    assert room.answers() == [f"{problem} Usage: `!say <times> <text>`"]


@pytest.mark.parametrize(
    ("words", "value"),
    [
        (["yes", "y", "true", "on", "1", "YES"], True),
        (["no", "n", "false", "off", "0", "No"], False),
    ],
)
async def test_yes_and_no_in_the_words_people_use(room, words, value) -> None:
    got = []

    @room.registry.command()
    async def loud(context: interactions.Context, on: bool) -> None:
        """Be loud."""
        got.append(on)

    for word in words:
        await room.say(f"!loud {word}")

    assert got == [value] * len(words)


async def test_people_channels_and_roles_as_a_mention_or_an_id(room) -> None:
    got = []

    @room.registry.command()
    async def give(
        context: interactions.Context,
        who: commands.UserId,
        where: commands.ChannelId,
        what: commands.RoleId | None = None,
    ) -> None:
        """Give a role."""
        got.append((who, where, what))

    room.discord.add_channel(8)
    sees = int(permissions.Permissions.VIEW_CHANNEL)
    room.discord.permissions[8, room.ada.id] = sees

    await room.say("!give <@7> <#8> <@&9>")
    await room.say("!give <@!7> 8 9")
    await room.say("!give 7 <#8>")
    await room.say("!give <#7> 8")

    assert got == [(7, 8, 9), (7, 8, 9), (7, 8, None)]
    assert [type(value) for value in got[0]] == [
        commands.UserId,
        commands.ChannelId,
        commands.RoleId,
    ]
    assert room.answers() == [
        "`who` must be a person. Usage: `!give <who> <where> [what]`"
    ]


async def test_a_choice_can_have_spaces_and_quotes_around_it(room) -> None:
    @room.registry.command()
    async def size(
        context: interactions.Context, size: Literal["Small", "Very large"]
    ) -> None:
        """Pick a size."""
        await context.respond(size)

    await room.say("!size very large")
    await room.say('!size "Very large"')
    await room.say("!size huge")

    assert room.answers() == [
        "Very large",
        "Very large",
        "`size` must be one of these: Small, Very large. "
        "Usage: `!size <size>`",
    ]


async def test_files_are_attachments_and_take_no_words(room) -> None:
    @room.registry.command()
    async def post(
        context: interactions.Context,
        picture: models.Attachment,
        text: str,
        sound: models.Attachment | None = None,
    ) -> None:
        """Post a picture."""
        names = [file.filename for file in (picture, sound) if file]
        await context.respond(f"{text}: {', '.join(names)}")

    await room.say("!post my new cat", files=["cat.png"])
    await room.say("!post both", files=["cat.png", "meow.ogg", "x"])
    await room.say("!post nothing")

    assert room.answers() == [
        "my new cat: cat.png",
        "both: cat.png, meow.ogg",
        "`picture` is missing. Attach a file. "
        "Usage: `!post <picture> <text> [sound]`",
    ]


# Who is heard, and when.


async def test_bots_and_webhooks_are_ignored(room, play) -> None:
    message = room.ada.write("!play thriller")

    for change in (
        {"author": room.ada.user | {"bot": True}},
        {"author": BOT},
        {"webhook_id": "9"},
    ):
        await room.reader.handle(decode("MESSAGE_CREATE", message | change))
    assert room.answers() == []

    await room.reader.handle(decode("MESSAGE_CREATE", message))
    assert room.answers() == ["thriller at 50"]


async def test_a_message_that_changes_does_not_run_its_command_again(
    room, play
) -> None:
    message = room.ada.write("!play thriller")

    await room.reader.handle(decode("MESSAGE_CREATE", message))
    # Discord sends this for an edit, but also for the preview of a link.
    await room.reader.handle(decode("MESSAGE_UPDATE", message))

    assert room.answers() == ["thriller at 50"]


@pytest.mark.parametrize(
    ("kind", "count"),
    [(0, 1), (19, 1), (18, 0), (24, 0), (99, 0)],
)
async def test_only_what_a_person_wrote_is_a_command(
    room, play, kind, count
) -> None:
    # The text of 18, "thread created", is the name of the thread.
    message = room.ada.write("!play thriller") | {"type": kind}

    await room.reader.handle(decode("MESSAGE_CREATE", message))

    assert room.answers() == ["thriller at 50"] * count


@pytest.mark.parametrize(
    "text",
    [
        "<@1> play thriller",
        "<@1>play thriller",
        "<@!1> play thriller",
        "<@!1>play thriller",
        "<@1>\nplay thriller",
    ],
)
async def test_a_mention_works_as_the_prefix(room, play, text) -> None:
    room.reader = chat.ChatReader(
        room.registry, room.rest
    )  # Only the mention works.

    await room.say(text)
    assert room.answers() == []  # It does not know its own ID yet.

    await room.connect()
    await room.say(text)
    await room.say("<@12> play thriller")
    await room.say("<@&1> play thriller")
    await room.say("hey <@1> play thriller")
    await room.say("!play thriller")

    assert room.answers() == ["thriller at 50"]


async def test_the_usage_after_a_mention_is_readable(room, play) -> None:
    await room.say("<@1> play")

    assert room.answers() == [
        "`song` is missing. Usage: `@phobos play <song> [volume]`"
    ]


async def test_the_usage_shows_the_prefix_and_no_extra_space(
    room, play
) -> None:
    await room.say(f"!{' ' * 3000}play")
    await room.say("!\n\n\nplay")
    await room.say("!  music")

    assert room.answers() == [
        "`song` is missing. Usage: `! play <song> [volume]`",
        "`song` is missing. Usage: `! play <song> [volume]`",
        "`! music` needs one of these after it: play.",
    ]


async def test_an_explanation_always_fits_into_one_message(room) -> None:
    async def nothing(context) -> None:
        """Do nothing."""

    choices = [f"{number:02}{'c' * 90}" for number in range(25)]
    more = {
        f"option_with_a_long_name_{number}": commands.integer("Any", default=1)
        for number in range(23)
    }
    song = commands.string("What to play", choices=choices)
    big = type("Big", (Play,), {"name": "big", "song": song} | more)
    tools = [
        commands.command(f"a-long-name-{number:03}", "Nothing", slash=False)
        for number in range(200)
    ]
    room.registry.add(big())
    room.registry.add(
        commands.Group("tools", "Tools", [tool(nothing) for tool in tools])
    )

    await room.say("!big nope")
    await room.say("!tools")

    first, second = room.answers()
    assert first.startswith("`song` must be one of these: 00ccc")
    assert "Usage: `!big <song> [volume] [option_with_a_long_name_0]" in first
    assert second.startswith(
        "`!tools` needs one of these after it: a-long-name-000, a-long"
    )
    for answer in (first, second):
        assert len(answer) <= 2000
        assert answer.endswith(" ...")


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "",
        "!",
        "!!!",
        "!nothing here",
        "! no command",
        "play thriller",
        "say !play thriller",
        "<@1>",
        "<@1> how are you?",
    ],
)
async def test_everything_else_stays_silent(room, play, caplog, text) -> None:
    caplog.set_level(logging.DEBUG, logger="phobos")

    await room.say(text)

    assert room.discord.calls == []
    assert caplog.records == []


async def test_a_slash_command_does_not_exist_in_chat(room) -> None:
    @room.registry.command("report", "Only slash", chat=False)
    async def report(context: interactions.Context) -> None:
        await context.respond("Never")

    room.registry.add(commands.Group("admin", "All slash", [report]))
    room.registry.add(commands.Group("tools", "Both", [report, Play()]))

    await room.say("!report")
    await room.say("!admin")
    await room.say("!admin report")
    assert room.answers() == []

    await room.say("!tools report")
    assert room.answers() == ["`!tools` needs one of these after it: play."]


async def test_a_group_without_a_command_says_what_it_has(room) -> None:
    lists = commands.Group("list", "Lists", [Play()])
    room.registry.add(commands.Group("music", "Music", [Play(), Say(), lists]))

    await room.say("!music")
    await room.say("!music dance")
    await room.say("!music list")
    await room.say("<@1> music")

    assert room.answers() == [
        "`!music` needs one of these after it: play, say, list.",
        "`!music` needs one of these after it: play, say, list.",
        "`!music list` needs one of these after it: play.",
        "`@phobos music` needs one of these after it: play, say, list.",
    ]


async def test_a_phone_may_start_a_command_with_a_capital(room, play) -> None:
    await room.say("!Play Thriller")
    await room.say("!Music Play Thriller")

    assert room.answers() == ["Thriller at 50"] * 2


async def test_a_plugin_that_is_off_here_says_only_that(room) -> None:
    lists = commands.Group("list", "Lists", [Play()])
    group = commands.Group("music", "Music", [Play(), lists])
    room.registry.add(
        group, is_enabled=lambda guild: guild != room.ada.guild_id
    )

    await room.say("!music play thriller")
    await room.say("!music play")
    await room.say("!music")
    await room.say("!music list")

    assert room.answers() == ["This is turned off in this server."] * 4


# Prefixes.


async def test_one_prefix_for_each_server_even_from_a_database(
    room, play
) -> None:
    class Reader(chat.ChatReader):
        @override
        async def prefix_for(self, event: events.MessageCreate) -> chat.Prefix:
            await asyncio.sleep(0)  # A database takes some time.
            own = {21: "?"}.get(event.guild_id or 0)
            return own or await super().prefix_for(event)

    room.reader = Reader(room.registry, room.rest, prefix="!")
    here = fake_discord.FakePerson(room.discord, guild_id=20, channel_id=5)
    there = fake_discord.FakePerson(room.discord, guild_id=21, channel_id=6)

    for person in (here, there):
        await room.say("!play one", person=person)
        await room.say("?play two", person=person)

    assert room.answers(5) == ["one at 50"]
    assert room.answers(6) == ["two at 50"]


async def test_several_prefixes_at_once(room, play) -> None:
    room.reader = chat.ChatReader(
        room.registry, room.rest, prefix=["!", "!!", "phobos"]
    )

    await room.say("!play one")
    await room.say("!!play two")
    await room.say("phobos play")

    assert room.answers() == [
        "one at 50",
        "two at 50",
        "`song` is missing. Usage: `phobos play <song> [volume]`",
    ]


@pytest.mark.parametrize("prefix", [["!", "!m", "!mu"], ["!mu", "!m", "!"]])
async def test_a_prefix_never_hides_a_command_of_another_one(
    room, play, prefix
) -> None:
    room.reader = chat.ChatReader(room.registry, room.rest, prefix=prefix)

    await room.say("!music play one")
    await room.say("!mplay two")
    await room.say("!music")
    await room.say("!muse")

    assert room.answers() == [
        "one at 50",
        "two at 50",
        "`!music` needs one of these after it: play.",
    ]


async def test_one_message_never_runs_two_commands(room, play) -> None:
    room.reader = chat.ChatReader(room.registry, room.rest, prefix=["!", "!p"])

    await room.say("!p p")  # Both prefixes lead to a command.

    assert room.answers() == ["p at 50"]


@pytest.mark.parametrize("prefix", ["", " ", ["!", ""]])
def test_an_empty_prefix_is_a_mistake(room, prefix) -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        chat.ChatReader(room.registry, room.rest, prefix=prefix)


def test_a_prefix_for_without_async_raises_at_the_start(room) -> None:
    class Reader(chat.ChatReader):
        @override
        def prefix_for(self, event: events.MessageCreate) -> str:  # type: ignore[override]
            return "?"

    with pytest.raises(
        errors.CommandError, match=r"Reader\.prefix_for.*async"
    ):
        Reader(room.registry, room.rest)


def test_a_reader_with_other_parameters_raises_at_the_start(room) -> None:
    class Lonely(chat.ChatReader):
        @override
        async def prefix_for(self) -> str:  # type: ignore[override]
            return "?"

    class Greedy(chat.ChatReader):
        @override
        def build_context(self, event, database):  # type: ignore[override]
            return None

    class Slow(chat.ChatReader):
        @override
        async def build_context(self, event):  # type: ignore[override]
            return super().build_context(event)

    with pytest.raises(
        errors.CommandError,
        match=r"Slow\.build_context: write it without async",
    ):
        Slow(room.registry, room.rest)
    with pytest.raises(
        errors.CommandError, match=r"Lonely\.prefix_for: it takes too few.*py,"
    ):
        Lonely(room.registry, room.rest)
    with pytest.raises(
        errors.CommandError, match=r"Greedy\.build_context: .*'database'"
    ):
        Greedy(room.registry, room.rest)


@pytest.mark.parametrize("answer", [LookupError("database"), ""])
async def test_a_broken_prefix_for_is_logged_and_a_mention_still_works(
    room, play, caplog, answer
) -> None:
    class Reader(chat.ChatReader):
        @override
        async def prefix_for(self, event: events.MessageCreate) -> chat.Prefix:
            if isinstance(answer, Exception):
                raise answer
            return answer

    room.reader = Reader(room.registry, room.rest)
    await room.connect()

    await room.say("!play thriller")
    await room.say("<@1> play thriller")

    assert room.answers() == ["thriller at 50"]
    (record,) = caplog.records
    assert record.getMessage() == "Reader.prefix_for failed"
    assert record.exc_info is not None


async def test_a_cancelled_task_in_prefix_for_is_only_an_error(
    room, play, caplog
) -> None:
    class Reader(chat.ChatReader):
        @override
        async def prefix_for(self, event: events.MessageCreate) -> chat.Prefix:
            lookup = asyncio.create_task(asyncio.sleep(60, "!"))
            lookup.cancel()
            return await lookup

    room.reader = Reader(room.registry, room.rest)

    await room.say("!play thriller")  # This is not cancelled.

    assert room.answers() == []
    (record,) = caplog.records
    assert record.exc_info[0] is errors.TaskCancelledError


# How commands run.


async def test_every_style_of_command_works_in_chat(room) -> None:
    class Roll(commands.Command):
        name = "one"
        description = "Roll"
        sides = commands.integer("How many", default=6)

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(str(self.sides))

    async def plain(context, sides) -> None:
        await context.respond(str(sides))

    @room.registry.command()
    async def two(context: interactions.Context, sides: int = 6) -> None:
        """Roll."""
        await context.respond(str(sides))

    options = {"sides": commands.integer("How many", default=6)}
    room.registry.add(Roll())
    room.registry.add(
        commands.command("three", "Roll", options=options)(plain)
    )

    for name in ("one", "two", "three"):
        await room.say(f"!{name}")
        await room.say(f"!{name} 20")

    assert room.answers() == ["6", "20"] * 3


async def test_fifty_people_at_once_never_share_their_options(room) -> None:
    class Echo(commands.Command):
        name = "echo"
        description = "Repeat"
        text = commands.string("What")

        @override
        async def run(self, context: interactions.Context) -> None:
            await asyncio.sleep(0.01)
            await context.respond(f"{context.user.id}: {self.text}")

    room.registry.add(Echo())
    people = [fake_discord.FakePerson(room.discord) for _ in range(50)]

    async with asyncio.TaskGroup() as group:
        for person in people:
            text = f"!echo I am {person.id}"
            group.create_task(room.say(text, person=person))

    assert sorted(room.answers()) == [
        f"{person.id}: I am {person.id}" for person in people
    ]


async def test_it_is_a_listener_for_any_dispatcher(room, play) -> None:
    seen = []

    class Reader(chat.ChatReader):
        @listeners.listen
        async def count(self, event: events.MessageCreate) -> None:
            seen.append(event.content)

    dispatcher = listeners.Dispatcher()
    remove = dispatcher.add_listener(
        Reader(room.registry, room.rest, prefix="!")
    )

    dispatcher.dispatch(decode("READY", READY))
    dispatcher.dispatch(
        decode("MESSAGE_CREATE", room.ada.write("<@1> play one"))
    )
    await dispatcher.finish()
    remove()
    dispatcher.dispatch(decode("MESSAGE_CREATE", room.ada.write("!play two")))
    await dispatcher.finish()

    assert room.answers() == ["one at 50"]
    assert seen == ["<@1> play one"]


async def test_an_error_stays_inside_and_shows_nothing_private(
    room, caplog
) -> None:
    @room.registry.command()
    async def login(context: interactions.Context, password: str) -> None:
        """Log in."""
        raise LookupError("no such account")

    @room.registry.command()
    async def pin(context: interactions.Context, pin: int) -> None:
        """Set a PIN."""

    caplog.set_level(logging.DEBUG, logger="phobos")
    await room.say("!login hunter2")
    await room.say("!pin 12e4")

    assert room.answers() == [
        "Something went wrong.",
        "`pin` must be a whole number. Usage: `!pin <pin>`",
    ]
    assert [
        record.getMessage()
        for record in caplog.records
        if record.levelno > logging.DEBUG
    ] == ["/login failed"]
    assert "hunter2" not in caplog.text
    assert "12e4" not in caplog.text


async def test_every_refusal_of_a_private_command_is_private(room) -> None:
    class Balance(commands.Command):
        name = "balance"
        description = "Show the money in an account"
        ephemeral = True
        account = commands.string("Which one", choices=["ada", "joint"])

        @override
        async def run(self, context: interactions.Context) -> None:
            raise errors.CheckFailedError("This account is closed.")

    remove = room.registry.add(Balance())
    await room.say("!balance")
    await room.say("!balance eve")
    await room.say("!balance ada")
    remove()
    room.registry.add(Balance(), is_enabled=lambda guild: False)
    await room.say("!balance eve")

    usage = "Usage: `!balance <account>`"
    assert room.private_answers() == [
        f"`account` is missing. {usage}",
        f"`account` must be one of these: ada, joint. {usage}",
        "This account is closed.",
        "This is turned off in this server.",
    ]
    assert room.answers() == []


class ListContext(interactions.Context):
    """Keeps every answer, and needs no network."""

    def __init__(self) -> None:
        super().__init__(user=models.User(id=models.Snowflake(7)))
        self.sent: list[str] = []

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self.sent.append(message.content)

    @override
    async def change(self, message: layouts.Message) -> None:
        self.sent[-1] = message.content

    @override
    async def fetch_permissions(self) -> permissions.Permissions:
        return permissions.Permissions(0)


async def test_another_context_makes_the_same_reader_work_without_network(
    room,
) -> None:
    client = restful.RESTClient("not-used")  # Nobody opens it.
    registry = commands.CommandRegistry(client)
    registry.add(Play())
    context = ListContext()

    class Reader(chat.ChatReader):
        @override
        def build_context(
            self, event: events.MessageCreate
        ) -> interactions.Context:
            return context

    room.reader = Reader(registry, client, prefix="!")
    for text in ("!play thriller", "!play", "!play x loud"):
        await room.say(text)

    usage = "Usage: `!play <song> [volume]`"
    assert context.sent == [
        "thriller at 50",
        f"`song` is missing. {usage}",
        f"`volume` must be a whole number. {usage}",
    ]
