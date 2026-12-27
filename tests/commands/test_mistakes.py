"""A mistake in a command is loud, and it comes before anybody uses it."""

from collections.abc import Callable
import contextlib
import random
import re
from typing import Annotated, override

import pytest

from fake_discord import interactions as fake_interactions
from phobos import commands
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import models


class NoCalls:
    """Sends nothing. These tests stop before that."""

    async def create_answer(self, *args, **more) -> None: ...

    async def edit_answer(self, *args, **more) -> None: ...

    async def delete_answer(self, *args, **more) -> None: ...

    async def send_follow_up(self, *args, **more) -> None: ...


@pytest.fixture
def registry() -> commands.CommandRegistry:
    return commands.CommandRegistry(NoCalls())


async def nothing(context: interactions.Context) -> None: ...


def simple(name: str = "ping", **settings) -> commands.FunctionCommand:
    return commands.command(name, "Answer", **settings)(nothing)


# Functions that Phobos could not call.


def needs_brackets(registry) -> None:
    @registry.command
    async def ping(context: interactions.Context) -> None:
        """Answer."""


def click_needs_brackets(registry) -> None:
    @registry.user_command
    async def greet(
        context: interactions.Context, person: models.User
    ) -> None: ...


def message_click_needs_brackets(registry) -> None:
    @registry.message_command
    async def quote(
        context: interactions.Context, message: models.Message
    ) -> None: ...


def not_async(registry) -> None:
    @registry.command()
    def ping(context: interactions.Context) -> None:
        """Answer."""


def wrong_kind_of_option(registry) -> None:
    @registry.command("roll", "Roll")
    async def roll(
        context: interactions.Context,
        sides: Annotated[int, commands.string("How many")],
    ) -> None: ...


async def roll(context, sides): ...


def option_without_parameter(registry) -> None:
    options = {
        "sides": commands.integer("How many"),
        "colour": commands.string("Which"),
    }
    registry.add(commands.command("roll", "Roll", options=options)(roll))


def parameter_without_option(registry) -> None:
    registry.add(commands.command("roll", "Roll", options={})(roll))


def user_command_for_a_message(registry) -> None:
    @registry.user_command("Read it")
    async def read(
        context: interactions.Context, message: models.Message
    ) -> None: ...


def suggestions_for_nothing(registry) -> None:
    command = simple()

    @command.suggests
    async def find(option: str, text: str) -> list[str]: ...


def error_handler_without_error(registry) -> None:
    @registry.handles_errors
    async def report(context: interactions.Context) -> None: ...


def error_handler_for_one_error(registry) -> None:
    @registry.handles_errors
    async def report(
        context: interactions.Context, error: LookupError
    ) -> None: ...


@pytest.mark.parametrize(
    ("mistake", "text"),
    [
        (needs_brackets, "Write @...command() above ping."),
        (click_needs_brackets, '@...user_command("Its name") above greet.'),
        (message_click_needs_brackets, "message_command needs brackets"),
        (not_async, "async def"),
        (wrong_kind_of_option, "sides"),
        (option_without_parameter, "colour"),
        (parameter_without_option, "sides"),
        (user_command_for_a_message, "read gets User"),
        (suggestions_for_nothing, "autocomplete=True"),
        (error_handler_without_error, "report"),
        (error_handler_for_one_error, "report gets Exception"),
    ],
)
def test_a_function_that_does_not_fit_raises_at_once(
    registry, mistake: Callable, text
) -> None:
    with pytest.raises((errors.CommandError, errors.SignatureError)) as info:
        mistake(registry)
    assert text in str(info.value)
    assert registry.payload() == []


# Commands that Discord would refuse.


class Nameless(commands.Command):
    description = "Answer"

    @override
    async def run(self, context: interactions.Context) -> None: ...


class Silent(Nameless):
    name = "silent"
    description = ""


class Hidden(Nameless):
    name = "hidden"

    def __init__(self) -> None:
        self.sides = commands.integer("How many")


class SlowRoll(Nameless):
    name = "roll"

    @override
    def run(self, context: interactions.Context) -> None: ...


class SlowSuggest(Nameless):
    name = "roll"

    @override
    def suggest(self, option: str, text: str) -> list[str]:
        return []


class SlowWave(commands.UserCommand):
    name = "Wave"

    @override
    async def run(
        self, context: interactions.Context, target: models.User, /
    ) -> None: ...

    @override
    def on_error(
        self, context: interactions.Context, error: Exception
    ) -> None: ...


class MixedRoll(Nameless):
    """Mixes the style of a function into a class."""

    name = "roll"

    @override
    async def run(self, context: interactions.Context, sides: int) -> None: ...


class EmptyRoll(Nameless):
    name = "roll"

    @override
    async def run(self) -> None: ...


class LonelyWave(commands.UserCommand):
    name = "Wave"

    @override
    async def run(self, context: interactions.Context) -> None: ...


class HalfError(Nameless):
    name = "roll"

    @override
    async def on_error(self, context: interactions.Context) -> None: ...


class HalfSuggest(Nameless):
    name = "roll"

    @override
    async def suggest(self, text: str) -> list[str]:
        return []


def group_in_itself() -> commands.Group:
    group = commands.Group("a", "A")
    group.add(group)
    return group


def full_group(count: int) -> commands.Group:
    return commands.Group(
        "full", "Full", [simple(f"c{n}") for n in range(count)]
    )


def deep_group() -> commands.Group:
    inner = commands.Group("c", "C", [simple()])
    return commands.Group("a", "A", [commands.Group("b", "B", [inner])])


def deep_group_from_above() -> commands.Group:
    middle = commands.Group("b", "B")
    group = commands.Group("a", "A", [middle])
    middle.add(commands.Group("c", "C", [simple()]))
    return group


def big_group() -> commands.Group:
    many = [
        commands.command(
            f"c{n}",
            "x" * 100,
            options={f"o{m}": commands.string("x" * 100) for m in range(4)},
        )(take_four)
        for n in range(17)
    ]
    return commands.Group("big", "Big", many)


async def take_four(context, o0, o1, o2, o3): ...


def big_choices(count: int) -> commands.FunctionCommand:
    """Returns a command that is large only because of its choices."""
    texts = [f"{number}".ljust(100, "x") for number in range(count)]
    options = {
        "o0": commands.string("First", choices=texts[:25]),
        "o1": commands.string("Second", choices=texts[25:]),
        "o2": commands.string("Third"),
        "o3": commands.string("Fourth"),
    }
    return commands.command("big", "Big", options=options)(take_four)


@pytest.mark.parametrize(
    ("make", "text"),
    [
        (Nameless, "Nameless: it has no name"),
        (Silent, "Silent: it has no description"),
        (Hidden, "Hidden: Phobos cannot see the option 'sides'"),
        (lambda: simple("Ping"), "'Ping'"),
        (lambda: simple("two words"), "'two words'"),
        (lambda: simple(""), "''"),
        (lambda: simple("x" * 33), "xxx"),
        (lambda: commands.command("ping", "x" * 101)(nothing), "101"),
        (lambda: commands.command("ping")(nothing), "no description"),
        (SlowRoll, "SlowRoll.run: write it with async def"),
        (SlowSuggest, "SlowSuggest.suggest: write it with async def"),
        (SlowWave, "SlowWave.on_error: write it with async def"),
        (MixedRoll, "MixedRoll.run: it asks for 'sides', but Phobos"),
        (MixedRoll, "belongs into the class, such as options"),
        (MixedRoll, f"It is in {__file__}, line "),
        (EmptyRoll, "EmptyRoll.run: it takes too few values"),
        (LonelyWave, "LonelyWave.run: it takes too few values"),
        (HalfError, "HalfError.on_error: it takes too few values"),
        (HalfSuggest, "HalfSuggest.suggest: it takes too few values"),
        (lambda: simple(aliases="p"), "aliases must be a list"),
        (lambda: simple(aliases=5), "aliases must be a list"),
        (lambda: simple(aliases=["P"]), "'P'"),
        (lambda: simple(slash=False, chat=False), "are both off"),
        (lambda: commands.Group("Music", "Music", [simple()]), "'Music'"),
        (lambda: commands.Group("music", "", [simple()]), "no description"),
        (lambda: full_group(26), "one too many"),
        (deep_group, "one group too deep"),
        (deep_group_from_above, "one group too deep"),
        (group_in_itself, "one group too deep"),
        (big_group, "8000"),
        (lambda: big_choices(40), "8000"),
        (lambda: commands.Group("a", "A", [nothing]), "is no command"),
        (lambda: commands.user_command("x" * 33)(hello), "menu"),
        (lambda: commands.user_command(" ")(hello), "menu"),
        (
            lambda: commands.Group(
                "music", "Music", [commands.user_command("Hi")(hello)]
            ),
            "cannot be in a group",
        ),
        (lambda: Nameless, "Add an object, such as Roll()"),
        (lambda: nothing, "or make a command of a function"),
    ],
)
def test_a_command_that_discord_would_refuse_raises_when_added(
    registry, make, text
) -> None:
    with pytest.raises(errors.CommandError) as info:
        registry.add(make())
    assert text in str(info.value)
    assert registry.payload() == []


async def hello(
    context: interactions.Context, person: models.User
) -> None: ...


def test_choices_count_as_much_as_discord_counts_them(registry) -> None:
    registry.add(big_choices(39))

    payload = models.decode(models.encode(registry.payload()), list)
    assert list(fake_interactions.find_problems(payload)) == []


def test_a_class_without_run_cannot_become_an_object() -> None:
    class Forgotten(commands.Command):
        name = "forgotten"
        description = "Do nothing"

    with pytest.raises(TypeError, match="run"):
        Forgotten()


def test_too_many_options_raise_in_the_class_already() -> None:
    many = {f"o{n}": commands.string("Text") for n in range(26)}

    with pytest.raises(errors.CommandError, match=r"Many.*25"):
        type("Many", (commands.Command,), many)


@pytest.mark.parametrize("name", ["name", "run", "checks", "slash", "options"])
def test_an_option_cannot_replace_a_part_of_the_command(name) -> None:
    with pytest.raises(errors.CommandError, match=f"Bad.{name}"):
        type("Bad", (commands.Command,), {name: commands.string("Text")})


def test_two_commands_cannot_have_the_same_name(registry) -> None:
    registry.add(simple("play", aliases=["p"]))
    registry.add(commands.user_command("play")(hello))  # Another menu.

    for name, aliases in (("play", []), ("pause", ["p"]), ("p", [])):
        with pytest.raises(errors.CommandError, match="taken by nothing"):
            registry.add(simple(name, aliases=aliases))
    with pytest.raises(errors.CommandError, match="'play' is taken"):
        registry.add(commands.user_command("play")(hello))
    with pytest.raises(errors.CommandError, match="/play is taken"):
        registry.add(commands.Group("play", "Play", [simple()]))
    # A command that was refused leaves nothing behind.
    assert len(registry.payload()) == 2
    assert registry.find(["pause"]) is None
    registry.add(simple("pause"))


def test_one_command_too_many_raises(registry) -> None:
    for number in range(100):
        registry.add(simple(f"c{number}"))
    for number in range(15):
        registry.add(commands.user_command(f"c{number}")(hello))

    with pytest.raises(errors.CommandError, match="allows 100"):
        registry.add(simple("more"))
    with pytest.raises(errors.CommandError, match="allows 15"):
        registry.add(commands.user_command("more")(hello))
    # Discord never sees a chat command, so it does not count.
    registry.add(simple("more", slash=False))
    assert len(registry.payload()) == 115


def test_a_group_that_grows_too_large_later_raises_before_the_upload(
    registry,
) -> None:
    group = commands.Group("music", "Music")
    registry.add(group)
    for command in big_group().shelf.content:
        group.add(command.command)

    with pytest.raises(errors.CommandError, match="8000"):
        registry.payload()


class Everywhere(commands.Command):
    """Has 7,701 characters, or more in the longest other languages."""

    name = "x"
    description = "y" * 100
    more = 0

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        german, french = models.Locale.GERMAN, models.Locale.FRENCH
        choice = models.CommandChoice(
            name="n" * 100,
            value="v" * 80,
            name_localizations={german: "n", french: "n" * (100 + self.more)},
        )
        option = models.CommandOption(
            type=models.OptionType.STRING,
            name="o" * 20,
            name_localizations={french: "o" * (20 + self.more)},
            description="d" * 80,
            description_localizations={german: "d" * (80 + self.more)},
            choices=(choice,) * 10,
        )
        return models.ApplicationCommand(
            name=self.name, description=self.description, options=(option,) * 4
        )

    @override
    async def run(self, context: interactions.Context) -> None:
        """Does nothing."""


def test_the_longest_language_counts_for_the_size(registry) -> None:
    """Discord takes the longest text of each field, and only that."""
    fits, too_large = Everywhere(), Everywhere()
    size = 1 + 100 + 4 * (20 + 80 + 10 * (100 + 80))
    fits.more = (8000 - size) // 48
    too_large.more = fits.more + 1

    registry.add(fits)()
    with pytest.raises(
        errors.CommandError, match=f"have {size + 48 * too_large.more} char"
    ):
        registry.add(too_large)


def test_a_command_with_a_run_of_its_own_kind_is_no_mistake(registry) -> None:
    class Own(commands.RunnableCommand):
        command_type = models.CommandType.CHAT_INPUT
        name = "own"

        @override
        def to_model(self) -> models.ApplicationCommand:
            return simple("own").to_model()

        async def run(self, context: interactions.Context) -> None: ...

    registry.add(Own())
    assert len(registry.payload()) == 1


def test_who_calls_suggest_differently_may_change_it(registry) -> None:
    class Song(commands.Command):
        name = "song"
        description = "Play"

        @override
        async def run(self, context: interactions.Context) -> None: ...

        @override
        async def suggest(self, option: str, text: str, limit: int) -> list:
            return []

        @override
        async def find_choices(self, name: str, text: str) -> tuple:
            await self.suggest(name, text, 5)
            return ()

    registry.add(Song())


# Checks and hooks in the wrong place.


@hooks.hook
async def timed(context: interactions.Context):
    yield


async def bare(context: interactions.Context):
    yield


class BareCall:
    async def __call__(self, context: interactions.Context):
        yield


@contextlib.contextmanager
def without_async(context: interactions.Context):
    yield


def not_async_check(context: interactions.Context) -> None: ...


async def lonely_check() -> None: ...


async def greedy_check(context: interactions.Context, level: int) -> None: ...


@contextlib.asynccontextmanager
async def lonely_hook():
    yield


@pytest.mark.parametrize(
    ("settings", "text"),
    [
        ({"checks": [not_async_check]}, "not_async_check cannot be a check"),
        ({"checks": [timed]}, "timed cannot be a check"),
        ({"checks": [hooks.Limit(1)]}, "Limit cannot be a check"),
        ({"checks": [hooks.Cooldown]}, "Cooldown cannot be a check"),
        ({"checks": [lonely_check]}, "lonely_check cannot be a check, bec"),
        ({"checks": [greedy_check]}, "it asks for 'level', but Phobos"),
        ({"checks": [greedy_check]}, f"It is in {re.escape(__file__)}, line"),
        ({"hooks": [lonely_hook]}, "lonely_hook cannot be a hook, because"),
        ({"hooks": [lonely_hook]}, f"It is in {re.escape(__file__)}, line"),
        ({"hooks": [5]}, "int cannot be a hook"),
        ({"checks": hooks.guild_only}, "checks must be a list"),
        ({"hooks": hooks.Limit(1)}, "hooks must be a list"),
        ({"hooks": [bare]}, "bare cannot be a hook"),
        ({"hooks": [BareCall()]}, "BareCall cannot be a hook"),
        ({"hooks": [without_async]}, "without_async cannot be a hook"),
        ({"hooks": [hooks.guild_only]}, "guild_only cannot be a hook"),
        ({"hooks": [hooks.Cooldown(1, seconds=1)]}, "Cooldown cannot be a"),
        ({"hooks": [hooks.Limit]}, "Limit cannot be a hook"),
        ({"hooks": timed}, "hooks must be a list"),
    ],
)
def test_checks_and_hooks_cannot_change_places(
    registry, settings, text
) -> None:
    with pytest.raises(errors.CommandError, match=text):
        registry.add(simple(**settings))
    with pytest.raises(errors.CommandError, match=text):
        registry.add(commands.Group("a", "A", [simple()], **settings))
    with pytest.raises(errors.CommandError, match=text):
        registry.add(simple(), **settings)
    with pytest.raises(errors.CommandError, match=text):
        commands.CommandRegistry(NoCalls(), **settings)
    assert registry.payload() == []


async def late_rule(guild_id: int) -> bool: ...


class LateRule:
    async def __call__(self, guild_id: int) -> bool: ...


@pytest.mark.parametrize(
    ("rule", "text"),
    [
        (late_rule, "is_enabled: it has async or yield"),
        (LateRule(), "is_enabled: it has async or yield"),
        (lambda: True, "is_enabled: it takes too few values"),
        (True, "is_enabled: it must be a function, but it is True"),
    ],
)
def test_a_rule_that_could_not_work_is_refused(registry, rule, text) -> None:
    for command in (simple(), commands.Group("a", "A", [simple()])):
        with pytest.raises(errors.CommandError, match=text):
            registry.add(command, is_enabled=rule)
    assert registry.payload() == []


@pytest.mark.parametrize(
    ("attributes", "text"),
    [
        ({"check": [hooks.guild_only]}, "'check'. Did you mean checks"),
        ({"hook": (hooks.Limit(1),)}, "'hook'. Did you mean hooks"),
        ({"ephemral": True}, "'ephemral'. Did you mean ephemeral"),
    ],
)
def test_a_class_with_a_typing_mistake_is_refused(
    registry, attributes, text
) -> None:
    async def run(self, context: interactions.Context) -> None: ...

    texts = {"name": "ban", "description": "Ban"}
    base = type("Base", (commands.Command,), {**texts, "run": run})
    wrong = type("Ban", (base,), attributes)
    # The mistake can stand in a class above, or in `__init__`.
    late = base()
    vars(late).update(attributes)

    for command in (wrong(), type("Child", (wrong,), {})(), late):
        with pytest.raises(errors.CommandError, match=text):
            registry.add(command)
    assert registry.payload() == []


def test_a_class_can_have_attributes_of_its_own(registry) -> None:
    class Library(commands.Command):
        name = "library"
        description = "Shows a book"
        books = ("Dune", "Emma")
        hook = "A captain has one."
        _checks = (hooks.guild_only,)
        checks = _checks

        async def run(self, context: interactions.Context) -> None: ...

        def check(self) -> bool:
            return True

    registry.add(Library())


# What Phobos lets through, Discord takes.


def test_random_commands_that_phobos_takes_are_fine_for_discord() -> None:
    chance = random.Random(6)
    letters = "aB-_é9 ü!ب"
    taken = 0
    for _ in range(3000):
        registry = commands.CommandRegistry(NoCalls())
        name = "".join(
            chance.choices(letters, k=chance.choice([0, 1, 5, 32, 33]))
        )
        text = "x" * chance.choice([0, 1, 100, 101])
        try:
            command = commands.command(name, text)(nothing)
            if chance.random() < 0.3:
                registry.add(commands.Group(name, text, [command]))
            else:
                registry.add(command)
        except errors.CommandError:
            continue
        payload = models.encode(registry.payload())
        problems = fake_interactions.find_problems(
            models.decode(payload, list)
        )
        assert list(problems) == []
        taken += 1
    assert taken > 100


@pytest.mark.parametrize(
    "decorate",
    [
        commands.command,
        commands.user_command,
        commands.message_command,
        commands.Group("mod", "Moderation").command,
    ],
)
def test_a_setting_that_does_not_exist_is_refused(decorate) -> None:
    # Without this, a command would run without its check.
    async def ban(context: interactions.Context) -> None: ...

    async def click(context: interactions.Context, target) -> None: ...

    is_click = "message" in str(decorate) or "user" in str(decorate)
    with pytest.raises(errors.CommandError) as caught:
        decorate("ban", check=[1])(click if is_click else ban)

    assert "there is no setting 'check'. Did you mean checks?" in str(
        caught.value
    )
