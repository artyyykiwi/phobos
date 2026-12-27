"""People use commands, and each of them gets the right answer."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
import json
from typing import Annotated, Literal, override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import restful
from phobos import shared
from phobos.interactions import contexts

APP = 9
PRIVATE = 1 << 6
THINKING = 1 << 7
OUTDATED = "This command has changed. Try again in a few minutes."


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
def registry(rest) -> commands.CommandRegistry:
    return commands.CommandRegistry(rest)


@pytest.fixture
def ada(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord)


@pytest.fixture
def bob(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord, name="bob")


def read(raw: dict) -> events.InteractionCreate:
    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    assert isinstance(event, events.InteractionCreate)
    return event


async def upload(registry, rest) -> None:
    await rest.set_commands(APP, registry.payload())


# The same command in every style.


class Roll(commands.Command):
    """Rolls a die."""

    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many sides", default=6)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"1 of {self.sides}")


def add_class(registry: commands.CommandRegistry) -> None:
    registry.add(Roll())


def add_docstring(registry: commands.CommandRegistry) -> None:
    @registry.command()
    async def roll(context: interactions.Context, sides: int = 6) -> None:
        """Roll a die.

        Args:
            context: Where to answer.
            sides: How many sides
        """
        await context.respond(f"1 of {sides}")


def add_annotations(registry: commands.CommandRegistry) -> None:
    @registry.command("roll", "Roll a die")
    async def roll(
        context: interactions.Context,
        sides: Annotated[int, commands.integer("How many sides")] = 6,
    ) -> None:
        await context.respond(f"1 of {sides}")


def add_listed_options(registry: commands.CommandRegistry) -> None:
    async def roll(context, sides):
        await context.respond(f"1 of {sides}")

    registry.add(
        commands.command(
            "roll",
            "Roll a die",
            options={"sides": commands.integer("How many sides", default=6)},
        )(roll)
    )


STYLES = [add_class, add_docstring, add_annotations, add_listed_options]


@pytest.mark.parametrize("add", STYLES)
async def test_all_four_styles_send_the_same_data_to_discord(
    discord, rest, registry, ada, add
) -> None:
    add(registry)
    await upload(registry, rest)

    assert discord.commands == [
        {
            "type": 1,
            "name": "roll",
            "description": "Roll a die",
            "options": [
                {"type": 4, "name": "sides", "description": "How many sides"}
            ],
        }
    ]
    await registry.handle(read(ada.use("roll")))
    assert ada.answer["message"]["content"] == "1 of 6"
    await registry.handle(read(ada.use("roll", sides=9)))
    assert ada.answer["message"]["content"] == "1 of 9"


async def test_every_kind_of_option_arrives_with_its_type(
    rest, registry, ada
) -> None:
    got: dict[str, object] = {}

    @registry.command()
    async def order(
        context: interactions.Context,
        *,
        dish: str,
        size: Literal["small", "large"],
        weight: float,
        member: commands.UserId,
        place: commands.ChannelId,
        group: commands.RoleId,
        photo: models.Attachment,
        hot: bool = False,
        note: str | None = None,
    ) -> None:
        """Order a meal."""
        got.update(locals())
        await context.respond("Fine")

    await upload(registry, rest)
    event = read(
        ada.use(
            "order",
            dish="soup",
            size="large",
            weight=2,
            member="11",
            place="12",
            group="13",
            photo="14",
        )
    )
    await registry.handle(event)

    assert ada.answer["message"]["content"] == "Fine"
    assert (got["dish"], got["size"], got["weight"]) == ("soup", "large", 2.0)
    assert isinstance(got["weight"], float)
    assert got["member"] == commands.UserId(11)
    assert got["place"] == commands.ChannelId(12)
    assert got["group"] == commands.RoleId(13)
    assert isinstance(got["photo"], models.Attachment)
    assert got["photo"].filename == "a.png"
    assert got["hot"] is False
    assert got["note"] is None


# Many people at once.


class Meet(commands.Command):
    """Waits for everybody, so all uses overlap."""

    name = "meet"
    description = "Wait for the others"
    number = commands.integer("Your number")

    def __init__(self, people: int) -> None:
        self.barrier = asyncio.Barrier(people)
        self.seen: dict[int, int] = {}
        self.mine = 0

    @override
    async def run(self, context: interactions.Context) -> None:
        self.mine = self.number
        self.seen[context.user.id] = self.number
        await self.barrier.wait()
        await context.respond(f"{self.number} {self.mine}")


async def test_fifty_people_at_once_never_share_their_options(
    discord, rest, registry
) -> None:
    command = Meet(50)
    registry.add(command)
    barrier = asyncio.Barrier(50)

    @registry.command()
    async def gather(context: interactions.Context, number: int) -> None:
        """Do the same as a function."""
        await barrier.wait()
        await context.respond(f"{number} {number}")

    await upload(registry, rest)
    people = [fake_discord.FakePerson(discord) for _ in range(50)]
    for name in ("meet", "gather"):
        raw = [one.use(name, number=n) for n, one in enumerate(people)]
        await asyncio.gather(*(registry.handle(read(one)) for one in raw))

        assert [one.answer["message"]["content"] for one in people] == [
            f"{number} {number}" for number in range(50)
        ]
    # What `__init__` made is shared, and `self.mine` is not.
    assert command.seen == {one.id: n for n, one in enumerate(people)}
    assert command.mine == 0


# Two seconds.


async def test_a_command_over_two_seconds_shows_thinking_and_then_its_answer(
    discord, rest, registry, ada
) -> None:
    @registry.command()
    async def slow(context: interactions.Context) -> None:
        """Take your time."""
        await asyncio.sleep(2.3)
        await context.respond("Finished")

    await upload(registry, rest)
    task = asyncio.create_task(registry.handle(read(ada.use("slow"))))
    await fake_discord.until(lambda: discord.answers, seconds=5)
    assert ada.answer["type"] == 5
    assert ada.answer["message"]["flags"] == THINKING
    await task

    assert ada.answer["message"]["content"] == "Finished"
    assert ada.answer["message"]["flags"] == 0
    assert discord.channels[0] == []


async def test_a_private_command_thinks_in_private(
    discord, rest, registry, ada, monkeypatch
) -> None:
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)

    @registry.command(ephemeral=True)
    async def slow(context: interactions.Context) -> None:
        """Take your time."""
        await fake_discord.until(lambda: discord.answers)
        await context.respond("My secret")

    await upload(registry, rest)
    await registry.handle(read(ada.use("slow")))

    assert ada.answer["message"]["content"] == "My secret"
    assert ada.answer["message"]["flags"] == PRIVATE
    assert discord.public == []


# Groups, suggestions and right clicks.


async def test_groups_and_their_groups_work(rest, registry, ada) -> None:
    admin = commands.Group("admin", "Tools", [Roll()])
    users = commands.Group("users", "People")

    @users.command()
    async def ban(context: interactions.Context, member: commands.UserId):
        """Ban someone."""
        await context.respond(f"Goodbye, {member}")

    admin.add(users)
    registry.add(admin)
    await upload(registry, rest)

    await registry.handle(read(ada.use("admin roll", sides=4)))
    assert ada.answer["message"]["content"] == "1 of 4"
    await registry.handle(read(ada.use("admin users ban", member="7")))
    assert ada.answer["message"]["content"] == "Goodbye, 7"


SONGS = [f"song {number}" for number in range(40)]


class Play(commands.Command):
    """Suggests songs."""

    name = "play"
    description = "Play a song"
    artist = commands.string("Who sings", default="anybody")
    song = commands.string("What", autocomplete=True, default="any song")

    @override
    async def suggest(self, option: str, text: str) -> Sequence[str]:
        assert option == "song"
        return [f"{one}, {self.artist}" for one in SONGS if text in one]

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(self.song)


async def test_suggestions_follow_what_someone_types(
    rest, registry, ada
) -> None:
    registry.add(commands.Group("music", "Music", [Play()]))
    await upload(registry, rest)

    typed = ada.type("music play", "song", "song 3", artist="Abba")
    await registry.handle(read(typed))
    assert ada.answer["type"] == 8
    assert ada.answer["data"]["choices"][:2] == [
        {"name": "song 3, Abba", "value": "song 3, Abba"},
        {"name": "song 30, Abba", "value": "song 30, Abba"},
    ]
    assert len(ada.answer["data"]["choices"]) == 11

    # Discord shows 25 and refuses more.
    await registry.handle(read(ada.type("music play", "song", "")))
    assert len(ada.answer["data"]["choices"]) == 25


async def test_a_function_can_suggest_names_and_ask_for_shared_values(
    rest, registry, ada
) -> None:
    registry.shared.put(dict, {"Thriller": 1, "Bad": 2})

    @registry.command()
    async def play(
        context: interactions.Context,
        song: Annotated[int, commands.integer("What", autocomplete=True)],
    ) -> None:
        """Play a song."""
        await context.respond(str(song))

    @play.suggests
    async def find(
        option: str, text: str, songs: shared.Shared[dict]
    ) -> dict[str, int]:
        return {name: n for name, n in songs.items() if text in name}

    await upload(registry, rest)
    # A person can write text into an option for numbers.
    await registry.handle(read(ada.type("play", "song", "Thr")))

    assert registry.list_missing() == []
    assert ada.answer["data"]["choices"] == [{"name": "Thriller", "value": 1}]


@pytest.mark.parametrize("found", [["x" * 101], [1], None])
async def test_wrong_suggestions_show_nothing_and_are_logged(
    rest, registry, ada, caplog, found
) -> None:
    @registry.command()
    async def play(
        context: interactions.Context,
        song: Annotated[str, commands.string("What", autocomplete=True)],
    ) -> None:
        """Play a song."""

    @play.suggests
    async def find(option: str, text: str):
        return found

    await upload(registry, rest)
    await registry.handle(read(ada.type("play", "song", "my secret")))

    assert ada.answer["data"]["choices"] == []
    assert "The suggestions of /play failed" in caplog.text
    assert "my secret" not in caplog.text


async def test_suggestions_still_come_after_someone_chose_a_file(
    rest, registry, ada, caplog
) -> None:
    class Send(commands.Command):
        name = "send"
        description = "Send a file"
        file = commands.attachment("Which", default=None)
        size = commands.integer("How large", default=1)
        label = commands.string("What to write", autocomplete=True)

        @override
        async def suggest(self, option: str, text: str) -> Sequence[str]:
            return [f"{self.file} {self.size}"]

        @override
        async def run(self, context: interactions.Context) -> None: ...

    registry.add(Send())
    await upload(registry, rest)
    # Nobody has checked what stands in the other options yet.
    for size, wanted in ((4, "None 4"), ("", "None 1")):
        raw = ada.type("send", "label", "r", file="14", size=size)
        assert "resolved" not in raw["data"]
        await registry.handle(read(raw))
        assert ada.answer["data"]["choices"] == [
            {"name": wanted, "value": wanted}
        ]
    assert caplog.records == []


async def test_suggestions_that_cannot_be_sent_stop_nothing(
    discord, rest, registry, ada, caplog
) -> None:
    class Say(Play):
        name = "say"

        @override
        async def suggest(self, option: str, text: str) -> Sequence[str]:
            return ["a\ud800"]  # Half a character, so no real text.

    registry.add(Say())
    await upload(registry, rest)
    await registry.handle(read(ada.type("say", "song", "a")))

    assert discord.answers == {}
    assert "/say could not suggest values" in caplog.text


async def test_suggestions_that_wait_for_a_cancelled_task_show_nothing(
    rest, registry, ada, caplog
) -> None:
    class Slow(Play):
        name = "slow"

        @override
        async def suggest(self, option: str, text: str) -> Sequence[str]:
            other = asyncio.create_task(asyncio.sleep(60))
            other.cancel()
            await other
            return ["never"]

    registry.add(Slow())
    await upload(registry, rest)
    await registry.handle(read(ada.type("slow", "song", "a")))

    assert ada.answer["data"]["choices"] == []
    assert "The suggestions of /slow failed" in caplog.text


async def test_suggestions_are_only_for_people_who_may_use_the_command(
    rest, registry, ada, caplog
) -> None:
    async def nobody(context: interactions.Context) -> None:
        raise errors.CheckFailedError("No.")

    cooldown = commands.Cooldown(1, seconds=60)
    group = commands.Group("music", "Music", [Play()], checks=[nobody])
    registry.add(group)
    registry.add(Play(), checks=[cooldown])
    off = commands.Group("off", "Off", [Play()])
    registry.add(off, is_enabled=lambda guild: False)
    await upload(registry, rest)

    for path in ("music play", "off play"):
        await registry.handle(read(ada.type(path, "song", "")))
        assert ada.answer["data"]["choices"] == []
    assert caplog.records == []  # To be refused is no error.
    # Typing is no use, so it does not start the cooldown.
    for _ in range(3):
        await registry.handle(read(ada.type("play", "song", "song 1")))
        assert ada.answer["data"]["choices"]
    await registry.handle(read(ada.use("play", song="song 1")))
    assert ada.answer["message"]["content"] == "song 1"


async def test_checks_guard_suggestions_but_hooks_do_not_run_for_them(
    rest, registry, ada
) -> None:
    log: list[str] = []

    async def owner_only(context: interactions.Context) -> None:
        raise errors.CheckFailedError("Only my owner may do that.")

    @hooks.hook
    async def closed(context: interactions.Context) -> AsyncGenerator[None]:
        log.append("hook")
        raise errors.CheckFailedError("Only my owner may do that.")
        yield

    guarded = commands.Group("safe", "Safe", [Play()], checks=[owner_only])
    registry.add(guarded, hooks=[closed])
    registry.add(commands.Group("open", "Open", [Play()], hooks=[closed]))
    await upload(registry, rest)

    counts = {}
    for name in ("safe", "open"):
        await registry.handle(read(ada.type(f"{name} play", "song", "")))
        counts[name] = len(ada.answer["data"]["choices"])
    assert counts == {"safe": 0, "open": 25}
    assert log == []

    # Nobody can use either of them.
    for name in ("safe", "open"):
        await registry.handle(read(ada.use(f"{name} play")))
        said = ada.answer["message"]["content"]
        assert said == "Only my owner may do that."
    assert log == ["hook", "hook"]


class Wave(commands.UserCommand):
    """A right click on a person, as a class."""

    name = "Wave at"

    @override
    async def run(
        self, context: interactions.Context, target: models.User, /
    ) -> None:
        await context.respond(f"Wave, {target.username}")


class Quote(commands.MessageCommand):
    """A right click on a message, as a class."""

    name = "Quote it"
    ephemeral = True

    @override
    async def run(
        self, context: interactions.Context, target: models.Message, /
    ) -> None:
        await context.respond(f"> {target.content}")


async def test_right_clicks_on_people_and_messages_work(
    discord, rest, registry, ada, bob
) -> None:
    registry.shared.put(str, "!")

    @registry.user_command("Say hello")
    async def hello(
        context: interactions.Context,
        person: models.User,
        end: shared.Shared[str],
    ) -> None:
        await context.respond(f"Hello, {person.username}{end}")

    @registry.message_command("Read it")
    async def loud(
        context: interactions.Context, message: models.Message
    ) -> None:
        await context.respond(message.content.upper())

    registry.add(Wave())
    registry.add(Quote())
    await upload(registry, rest)
    discord.fill(5, 1)
    message = discord.channels[5][0] | {"content": "good news"}

    for name, kind, target, text, flags in (
        ("Say hello", 2, bob.user, "Hello, bob!", 0),
        ("Wave at", 2, bob.user, "Wave, bob", 0),
        ("Read it", 3, message, "GOOD NEWS", 0),
        ("Quote it", 3, message, "> good news", PRIVATE),
    ):
        await registry.handle(read(ada.right_click(name, kind, target)))
        assert ada.answer["message"]["content"] == text
        assert ada.answer["message"]["flags"] == flags


# Errors.


async def test_after_an_error_only_the_person_reads_one_short_sentence(
    discord, rest, registry, ada, caplog
) -> None:
    @registry.command()
    async def login(context: interactions.Context, code: str) -> None:
        """Log in."""
        raise LookupError("no such row")

    await upload(registry, rest)
    await registry.handle(read(ada.use("login", code="hunter2")))

    assert ada.answer["message"]["content"] == "Something went wrong."
    assert ada.answer["message"]["flags"] == PRIVATE
    assert discord.public == []
    (record,) = caplog.records
    assert record.getMessage() == "/login failed"
    assert "LookupError: no such row" in caplog.text
    assert "hunter2" not in caplog.text
    assert ada.tokens[-1] not in caplog.text


async def test_an_error_after_a_public_answer_is_still_private(
    discord, rest, registry, ada
) -> None:
    @registry.command()
    async def work(context: interactions.Context) -> None:
        """Work."""
        await context.respond("Started")
        raise LookupError

    await upload(registry, rest)
    await registry.handle(read(ada.use("work")))

    assert discord.public == ["Started"]
    (last,) = discord.channels[0]
    assert last["content"] == "Something went wrong."
    assert last["flags"] == PRIVATE


async def test_an_error_goes_to_the_command_and_then_to_the_bot(
    rest, registry, ada, caplog
) -> None:
    registry.shared.put(list, reports := [])

    @registry.command()
    async def divide(context: interactions.Context, a: int, b: int) -> None:
        """Divide two numbers."""
        await context.respond(str(a / b))

    @divide.handles_errors
    async def explain(context: interactions.Context, error: Exception) -> None:
        if not isinstance(error, ZeroDivisionError):
            raise error
        await context.respond("You cannot divide by zero.")

    @registry.command()
    async def lookup(context: interactions.Context) -> None:
        """Find nothing."""
        raise LookupError

    @registry.handles_errors
    async def report(
        context: interactions.Context,
        error: Exception,
        reports: shared.Shared[list],
    ) -> None:
        reports.append(type(error))
        await context.respond("We know about it.", private=True)

    await upload(registry, rest)
    await registry.handle(read(ada.use("divide", a=6, b=0)))
    assert ada.answer["message"]["content"] == "You cannot divide by zero."
    assert reports == []
    await registry.handle(read(ada.use("lookup")))
    assert ada.answer["message"]["content"] == "We know about it."
    assert reports == [LookupError]
    assert caplog.records == []


async def test_a_class_handles_its_errors_with_on_error(
    rest, registry, ada
) -> None:
    class Divide(commands.Command):
        name = "divide"
        description = "Divide two numbers"
        a = commands.integer("The first")
        b = commands.integer("The second")

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(str(self.a / self.b))

        @override
        async def on_error(
            self, context: interactions.Context, error: Exception
        ) -> None:
            await context.respond(f"You cannot divide {self.a} by zero.")

    registry.add(Divide())
    await upload(registry, rest)
    await registry.handle(read(ada.use("divide", a=6, b=0)))

    assert ada.answer["message"]["content"] == "You cannot divide 6 by zero."


# Shared values.


class Transaction:
    """Remembers how it ended."""

    ended = "open"


async def test_a_transaction_closes_after_success_and_sees_a_failure(
    rest, registry, ada
) -> None:
    opened: list[Transaction] = []

    class Open:
        async def __aenter__(self) -> Transaction:
            opened.append(Transaction())
            return opened[-1]

        async def __aexit__(self, kind, error, trace) -> bool:
            opened[-1].ended = "undone" if error else "saved"
            return True  # It cannot hide the error.

    @registry.command()
    async def pay(
        context: interactions.Context,
        transaction: shared.Shared[Transaction],
        amount: int,
    ) -> None:
        """Pay."""
        assert transaction.ended == "open"
        if amount < 0:
            raise ValueError(amount)
        await context.respond("Paid")

    assert registry.list_missing() == [
        "/pay wants 'transaction', but no Transaction was shared. "
        "Call share(Transaction, ...) first."
    ]
    registry.shared.put_opener(Transaction, Open)
    assert registry.list_missing() == []
    await upload(registry, rest)
    assert len(registry.payload()[0].options) == 1

    await registry.handle(read(ada.use("pay", amount=1)))
    assert ada.answer["message"]["content"] == "Paid"
    await registry.handle(read(ada.use("pay", amount=-1)))
    assert ada.answer["message"]["content"] == "Something went wrong."
    assert [one.ended for one in opened] == ["saved", "undone"]


# Discord and the bot disagree.


async def test_a_command_that_is_gone_or_changed_says_so_in_private(
    discord, rest, registry, ada, caplog
) -> None:
    remove = registry.add(Roll())
    remove_wave = registry.add(Wave())
    await upload(registry, rest)
    uses = [
        ada.use("roll", sides=3),
        ada.type("roll", "sides", "3"),
        ada.right_click("Wave at", 2, ada.user),
    ]
    remove()
    remove_wave()

    @registry.command("roll", "Roll a coin")
    async def roll(context: interactions.Context, coins: int) -> None: ...

    for use in uses[::2]:
        await registry.handle(read(use))
    await registry.handle(read(ada.use("roll")))
    assert ada.answer["message"]["content"] == OUTDATED
    await registry.handle(read(uses[1]))

    answers = [discord.answers.get(token) for token in ada.tokens]
    assert [one["message"]["content"] for one in answers[::2]] == [
        OUTDATED,
        OUTDATED,
    ]
    assert discord.public == []
    assert len(caplog.records) == 3
    assert caplog.text.count("rest.set_commands") == 3
    assert "/roll" in caplog.text
    assert "'Wave at'" in caplog.text


async def test_an_option_that_the_command_does_not_know_is_not_ignored(
    discord, rest, registry, ada
) -> None:
    registry.add(Roll())
    await upload(registry, rest)
    raw = ada.use("roll", sides=3)
    raw["data"]["options"].append({"name": "in_secret", "type": 5})

    await registry.handle(read(raw))

    assert ada.answer["message"]["content"] == OUTDATED
    assert discord.public == []


@pytest.mark.parametrize("value", [None, "abc", True, [], {}, "15"])
async def test_a_file_that_discord_did_not_send_is_refused(
    discord, rest, registry, ada, value
) -> None:
    @registry.command()
    async def send(
        context: interactions.Context, file: models.Attachment
    ) -> None:
        """Send a file."""

    await upload(registry, rest)
    raw = ada.use("send", file="14")
    raw["data"]["options"][0]["value"] = value

    await registry.handle(read(raw))

    assert ada.answer["message"]["content"] == "`file` must be a file."
    assert discord.public == []


async def test_a_button_a_form_and_a_ping_are_for_others(
    discord, registry, ada
) -> None:
    discord.fill(5, 1)
    raw = ada.click("yes", discord.channels[5][0])

    await registry.handle(read(raw))
    await registry.handle(read(raw | {"type": 5}))
    await registry.handle(read(raw | {"type": 77}))

    assert discord.calls == []
