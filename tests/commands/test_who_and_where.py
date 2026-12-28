"""One word says who may use something. It hides it, and it checks."""

from collections.abc import AsyncIterator, Callable, Sequence
import json
from typing import Any, override

import pytest

from commands import stages
import fake_discord
from phobos import bot
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import testing

Permissions = permissions.Permissions
BAN = Permissions.BAN_MEMBERS
NOT_ALLOWED = "You need these permissions: Ban Members."
ONLY_IN_SERVERS = "This only works in a server."
IN_SERVERS = (models.InteractionContextType.GUILD,)


@pytest.fixture
async def stage() -> AsyncIterator[stages.Stage]:
    async with stages.open_stage() as stage:
        yield stage


async def ban(context: interactions.Context) -> None:
    """Ban somebody."""
    await context.respond("BANNED")


class Ban(commands.Command):
    name = "ban"
    description = "Ban somebody"

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("BANNED")


class GuardedBan(Ban):
    needs = BAN


class LateBan(Ban):
    def __init__(self) -> None:
        self.needs = BAN


STYLES: list[Callable[[], commands.Command]] = [
    lambda: commands.command(needs=BAN)(ban),
    lambda: commands.FunctionCommand(ban, needs=BAN),
    GuardedBan,
    LateBan,
]


@pytest.mark.parametrize("make", STYLES)
async def test_needs_hides_a_command_and_checks_the_person(
    stage, make
) -> None:
    stage.registry.add(make())
    (model,) = stage.registry.payload()

    assert model.default_member_permissions == BAN
    assert model.contexts == IN_SERVERS
    assert await stage.use(stage.ada, "ban") == NOT_ALLOWED
    assert await stage.use(stage.boss, "ban") == "BANNED"
    # Discord hides it there, but an old form of it can still arrive.
    assert await stage.use(stage.stranger, "ban") == ONLY_IN_SERVERS
    # In chat, nothing is hidden, so only the check helps.
    assert await stage.say(stage.ada, "!ban") == [NOT_ALLOWED]
    assert await stage.say(stage.boss, "!ban") == ["BANNED"]


async def test_needs_with_a_decorator_of_a_registry(stage) -> None:
    @stage.registry.command(needs=BAN)
    async def ban(context: interactions.Context) -> None:
        """Ban somebody."""
        await context.respond("BANNED")

    assert await stage.use(stage.ada, "ban") == NOT_ALLOWED
    assert await stage.use(stage.boss, "ban") == "BANNED"


async def test_needs_runs_before_every_other_check(stage) -> None:
    log: list[str] = []

    def note(name: str) -> hooks.Check:
        async def check(context: interactions.Context) -> None:
            log.append(name)

        return check

    registry = commands.CommandRegistry(stage.rest, checks=[note("bot")])
    registry.add(
        commands.Group(
            "mod",
            "Moderation",
            [commands.command(needs=BAN, checks=[note("command")])(ban)],
            checks=[note("group")],
        ),
        checks=[note("plugin")],
    )
    stage.registry = registry

    assert await stage.use(stage.ada, "mod ban") == NOT_ALLOWED
    assert log == []
    assert await stage.use(stage.boss, "mod ban") == "BANNED"
    assert log == ["bot", "plugin", "group", "command"]


async def test_nobody_else_can_use_up_a_cooldown(stage) -> None:
    slow = hooks.Cooldown(1, seconds=60, by=hooks.everyone)
    stage.registry.add(commands.command(needs=BAN, checks=[slow])(ban))

    for _ in range(3):
        assert await stage.use(stage.ada, "ban") == NOT_ALLOWED
    assert await stage.use(stage.boss, "ban") == "BANNED"


# Groups.


class Mod(commands.Group):
    needs = BAN


@pytest.mark.parametrize(
    "make",
    [
        lambda: commands.Group("mod", "Mods", [Ban()], needs=BAN),
        lambda: Mod("mod", "Mods", [Ban()]),
        lambda: Mod("mod", "Mods", [Ban()], guild_only=False, checks=[]),
    ],
)
async def test_a_group_hides_and_checks_everything_in_it(stage, make) -> None:
    stage.registry.add(make())
    (model,) = stage.registry.payload()

    assert model.default_member_permissions == BAN
    assert model.contexts == IN_SERVERS
    assert await stage.use(stage.ada, "mod ban") == NOT_ALLOWED
    assert await stage.use(stage.boss, "mod ban") == "BANNED"
    assert await stage.say(stage.ada, "!mod ban") == [NOT_ALLOWED]


@pytest.mark.parametrize("make", STYLES)
async def test_a_command_inside_a_group_only_checks(stage, make) -> None:
    @commands.command()
    async def rules(context: interactions.Context) -> None:
        """Show the rules."""
        await context.respond("Be nice")

    inner = commands.Group("deep", "Deep", [make()], needs=BAN)
    stage.registry.add(commands.Group("mod", "Mods", [rules, make(), inner]))
    (model,) = stage.registry.payload()

    assert model.default_member_permissions is None
    assert model.contexts is None
    assert await stage.use(stage.ada, "mod rules") == "Be nice"
    for path in ("mod ban", "mod deep ban"):
        assert await stage.use(stage.ada, path) == NOT_ALLOWED
        assert await stage.use(stage.boss, path) == "BANNED"
        assert await stage.say(stage.ada, f"!{path}") == [NOT_ALLOWED]


class OwnModel(GuardedBan):
    """Knows better what Discord shall show."""

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        assert model is not None
        return models.replace(
            model, default_member_permissions=None, contexts=None
        )


class OldModel(GuardedBan):
    """Builds all of it, as a class for an older version."""

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        return models.ApplicationCommand(
            name=self.name,
            description=self.description,
            default_member_permissions=Permissions.KICK_MEMBERS,
        )


async def test_a_model_of_your_own_wins_and_the_check_stays(stage) -> None:
    stage.registry.add(OwnModel())
    (model,) = stage.registry.payload()
    assert model.default_member_permissions is None
    assert model.contexts is None
    assert await stage.use(stage.ada, "ban") == NOT_ALLOWED

    old = commands.CommandRegistry(stage.rest)
    old.add(OldModel())
    (model,) = old.payload()
    assert model.default_member_permissions == Permissions.KICK_MEMBERS

    # Inside a group, only what `needs` itself wrote is fine.
    with pytest.raises(errors.CommandError, match="only for a whole group"):
        old.add(commands.Group("mod", "Mods", [OldModel()]))


# Only in servers, and only for adults.


@pytest.mark.parametrize(
    "make",
    [
        lambda: commands.command(guild_only=True)(ban),
        lambda: commands.FunctionCommand(ban, guild_only=True),
        type("Here", (Ban,), {"guild_only": True}),
    ],
)
async def test_guild_only_hides_and_checks(stage, make) -> None:
    stage.registry.add(make())
    stage.registry.add(commands.Group("mod", "Mods", [make()]))
    alone, group = stage.registry.payload()

    assert alone.contexts == IN_SERVERS
    assert alone.default_member_permissions is None
    assert group.contexts is None  # Discord cannot hide only a part.
    for path in ("ban", "mod ban"):
        assert await stage.use(stage.ada, path) == "BANNED"
        assert await stage.use(stage.stranger, path) == ONLY_IN_SERVERS
        assert await stage.say(stage.stranger, f"!{path}") == [ONLY_IN_SERVERS]


async def test_guild_only_and_nsfw_for_a_whole_group(stage) -> None:
    class Late(commands.Group):
        guild_only = True
        nsfw = True

    stage.registry.add(
        commands.Group("a", "A", [Ban()], guild_only=True, nsfw=True)
    )
    stage.registry.add(Late("b", "B", [Ban()]))
    stage.registry.add(Late("c", "C", [Ban()], guild_only=False, nsfw=False))
    first, second, third = stage.registry.payload()

    for model in (first, second):
        assert (model.contexts, model.nsfw) == (IN_SERVERS, True)
    assert (third.contexts, third.nsfw) == (None, False)
    assert await stage.use(stage.stranger, "a ban") == ONLY_IN_SERVERS
    assert await stage.use(stage.stranger, "c ban") == "BANNED"


@pytest.mark.parametrize(
    "make",
    [
        lambda: commands.command(nsfw=True)(ban),
        type("Adult", (Ban,), {"nsfw": True}),
        lambda: commands.Group("ban", "B", [Ban()], nsfw=True),
    ],
)
async def test_nsfw_is_uploaded_and_holds_in_chat_too(stage, make) -> None:
    command = make()
    stage.registry.add(command)
    (model,) = stage.registry.payload()
    text = "!ban ban" if isinstance(command, commands.Group) else "!ban"
    refusal = ["This only works in an age-restricted channel."]
    places = stage.discord.places
    stage.discord.add_channel(5)

    assert model.nsfw
    assert await stage.say(stage.ada, text) == refusal
    places[5]["nsfw"] = True
    assert await stage.say(stage.ada, text) == ["BANNED"]
    # A thread has the rule of the channel around it.
    stage.discord.add_channel(5, kind=11)
    stage.discord.add_channel(6)
    places[5]["parent_id"] = "6"
    assert await stage.say(stage.ada, text) == refusal
    places[6]["nsfw"] = True
    assert await stage.say(stage.ada, text) == ["BANNED"]
    # The parent of an ordinary channel is only a category.
    stage.discord.add_channel(5)
    places[5]["parent_id"] = "6"
    assert await stage.say(stage.ada, text) == refusal
    # Nobody knows how old somebody is in a direct message.
    places[5]["nsfw"] = True
    assert await stage.say(stage.stranger, text) == refusal


@pytest.mark.parametrize(
    "make",
    [
        lambda: commands.command(nsfw=True)(ban),
        type("Adult", (Ban,), {"nsfw": True}),
        lambda: commands.Group("ban", "B", [Ban()], nsfw=True),
    ],
)
def test_nsfw_inside_a_group_is_refused_at_once(make) -> None:
    group = commands.Group("mod", "Mods")

    with pytest.raises(
        errors.CommandError,
        match=r"(ban|Adult).*: Discord knows nsfw .*nsfw=True",
    ):
        group.add(make())
    assert group.shelf.content == ()


# Right clicks.


@pytest.mark.parametrize("kind", [2, 3])
async def test_a_right_click_has_the_same_settings(stage, kind) -> None:
    make = (
        stage.registry.user_command
        if kind == 2
        else stage.registry.message_command
    )

    async def work(context: interactions.Context, target: Any) -> None:
        await context.respond("BANNED")

    make("Ban", needs=BAN)(work)
    make("Look", guild_only=True, nsfw=True)(work)
    first, second = stage.registry.payload()
    await stage.rest.set_commands(9, [first, second])

    assert first.default_member_permissions == BAN
    assert first.contexts == second.contexts == IN_SERVERS
    assert (first.nsfw, second.nsfw) == (False, True)
    target = {
        "id": "7",
        "username": "eve",
        "channel_id": "5",
        "author": {"id": "8", "username": "eve"},
    }
    for person, name, text in (
        (stage.ada, "Ban", NOT_ALLOWED),
        (stage.boss, "Ban", "BANNED"),
        (stage.stranger, "Ban", ONLY_IN_SERVERS),
        (stage.stranger, "Look", ONLY_IN_SERVERS),
        (stage.ada, "Look", "BANNED"),
    ):
        raw = person.right_click(name, kind, target)
        assert await stage.send(person, raw) == text


async def test_a_right_click_as_a_class_has_them_too(stage) -> None:
    class BanPerson(commands.UserCommand):
        name = "Ban"
        needs = BAN

        @override
        async def run(
            self, context: interactions.Context, target: models.User, /
        ) -> None:
            await context.respond("BANNED")

    stage.registry.add(BanPerson())
    (model,) = stage.registry.payload()
    await stage.rest.set_commands(9, [model])

    assert model.default_member_permissions == BAN
    for person, text in ((stage.ada, NOT_ALLOWED), (stage.boss, "BANNED")):
        raw = person.right_click("Ban", 2, {"id": "7", "username": "eve"})
        assert await stage.send(person, raw) == text


# Buttons, menus, forms and pages. Discord hides nothing there.


class Yes(components.Button[components.Empty]):
    name = "class"
    label = "Yes"
    state_type = components.Empty
    needs = BAN

    @override
    async def click(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond("BANNED")


@components.button("function", "Yes", components.Empty, needs=BAN)
async def yes(context: interactions.Context, state: components.Empty) -> None:
    await context.respond("BANNED")


class Why(components.Menu[components.Empty]):
    name = "why"
    choices = ("Spam", "Other")
    state_type = components.Empty
    needs = BAN

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.respond("BANNED")


class Reason(components.Form[components.Empty]):
    name = "reason"
    title = "Why?"
    state_type = components.Empty
    needs = BAN
    text = components.TextField("Why?")

    @override
    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond("BANNED")


@pytest.mark.parametrize("component", [Yes(), yes, Why(), Reason()])
async def test_a_component_checks_the_person_first(stage, component) -> None:
    log: list[str] = []

    async def note(context: interactions.Context) -> None:
        log.append("bot")

    stage.buttons = components.ComponentRegistry(stage.rest, checks=[note])
    stage.buttons.add(component)

    @stage.registry.command()
    async def show(context: interactions.Context) -> None:
        """Show it."""
        built = component.build(components.Empty())
        if isinstance(component, components.Form):
            await context.open_form(built)
        else:
            await context.respond("Here", components=[layouts.row(built)])

    def act(person: fake_discord.FakePerson) -> dict[str, Any]:
        if isinstance(component, components.Form):
            return person.fill(text="Because")
        message = person.answer["message"]
        if isinstance(component, components.Menu):
            return person.pick(message, "Spam")
        return person.press("Yes", message)

    for person, text, seen in (
        (stage.ada, NOT_ALLOWED, []),
        (stage.boss, "BANNED", ["bot"]),
        (stage.stranger, ONLY_IN_SERVERS, []),
    ):
        await stage.rest.set_commands(9, stage.registry.payload())
        raw = person.use("show")
        await stage.registry.handle(
            events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
        )
        assert await stage.send(person, act(person)) == text
        assert log == seen
        log.clear()


async def test_pages_check_whoever_opens_them(stage) -> None:
    class Bans(components.Pages):
        name = "bans"
        needs = BAN

        @override
        async def count(self) -> int:
            return 2

        @override
        async def show(self, number: int) -> layouts.Message:
            return layouts.Message(content=f"Page {number}")

    pages = Bans()
    stage.buttons.add(pages)
    ada = testing.FakeContext()
    boss = testing.FakeContext(allowed=BAN)

    with pytest.raises(errors.CheckFailedError, match="Ban Members"):
        await pages.open(ada)
    await pages.open(boss)
    assert boss.answers[0].content == "Page 0"


async def test_a_test_runs_the_check_too() -> None:
    boss = testing.FakeContext(allowed=BAN)

    for make in STYLES:
        (answer,) = await testing.run(make())
        assert answer.content == NOT_ALLOWED
        (answer,) = await testing.run(make(), boss)
        assert answer.content == "BANNED"
        assert await testing.say("!ban", make()) == [NOT_ALLOWED]
    adult = commands.command(nsfw=True)(ban)
    assert await testing.say("!ban", adult) == ["BANNED"]


# Mistakes.


def built(**settings: Any) -> commands.Command:
    return commands.command(**settings)(ban)


@pytest.mark.parametrize(
    "value",
    [[BAN], (BAN, BAN), "BAN_MEMBERS", 4, Permissions(0), True, BAN.name],
)
def test_needs_must_be_a_permission(value) -> None:
    registry = commands.CommandRegistry(testing.FakeRESTClient())
    text = r"needs must be a permission, such as .*BAN_MEMBERS.*with \|"

    with pytest.raises(errors.CommandError, match=f"^ban: {text}"):
        built(needs=value)
    for thing in (
        type("Wrong", (Ban,), {"needs": value})(),
        commands.Group("mod", "Mods", [Ban()], needs=value),
        type("Mods", (commands.Group,), {"needs": value})("m", "M", [Ban()]),
    ):
        with pytest.raises(errors.CommandError, match=text):
            registry.add(thing)
    with pytest.raises(errors.CommandError, match=f"^yes: {text}"):

        @components.button("yes", "Yes", components.Empty, needs=value)
        async def yes(
            context: interactions.Context, state: components.Empty
        ) -> None: ...


def test_needs_in_a_decorator_cannot_be_none() -> None:
    # It would look closed, and let everybody in.
    with pytest.raises(errors.CommandError, match="needs must be"):
        built(needs=None)


@pytest.mark.parametrize("name", ["needs", "guild_only", "nsfw", "checks"])
async def test_none_opens_no_group(name) -> None:
    # A wrong key in a dict gives `None`, and it would look closed.
    text = rf"Group\('mod'\): {name} must be"
    app = bot.Bot("token")
    registry = commands.CommandRegistry(testing.FakeRESTClient())
    nothing: Any = {name: None}

    async def in_a_plugin() -> None:
        plugin = plugins.Plugin("moderation")
        plugin.group("mod", "Mods", **nothing)
        await app.plugins.load(plugin)

    for add in (
        lambda: registry.group("mod", "Mods", **nothing),
        lambda: registry.add(commands.Group("mod", "Mods", **nothing)),
        lambda: registry.add(Mod("mod", "Mods", **nothing)),
        lambda: registry.group("all", "All").group("mod", "Mods", **nothing),
        lambda: app.group("mod", "Mods", **nothing),
    ):
        with pytest.raises(errors.CommandError, match=text):
            add()
    with pytest.raises(errors.PhobosError, match=text):
        await in_a_plugin()


@pytest.mark.parametrize("value", [[BAN], "BAN_MEMBERS", (BAN, BAN), 4])
def test_the_check_wants_one_permission_too(value) -> None:
    with pytest.raises(ValueError, match=r"Join several with \|\."):
        hooks.Needs(value)


@pytest.mark.parametrize(
    ("name", "value", "meant"),
    [
        ("need", BAN, "needs"),
        ("need", [BAN], "needs"),
        ("need", (BAN,), "needs"),
        ("guilds_only", True, "guild_only"),
        ("guild_ony", True, "guild_only"),
    ],
)
def test_a_wrong_word_is_refused_in_every_style(name, value, meant) -> None:
    registry = commands.CommandRegistry(testing.FakeRESTClient())

    with pytest.raises(errors.CommandError, match=f"Did you mean {meant}"):
        built(**{name: value})
    for thing in (
        type("Wrong", (Ban,), {name: value})(),
        type("Mods", (commands.Group,), {name: value})("m", "M", [Ban()]),
    ):
        with pytest.raises(errors.CommandError, match=f"mean {meant}"):
            registry.add(thing)


def test_a_list_with_a_close_name_is_no_mistake() -> None:
    class Shop(Ban):
        need = ("bread", "milk")
        needed = 5

    commands.CommandRegistry(testing.FakeRESTClient()).add(Shop())


@pytest.mark.parametrize("name", ["guild_only", "nsfw"])
@pytest.mark.parametrize("value", [hooks.guild_only, None, 1, "yes"])
def test_a_switch_is_only_true_or_false(name, value) -> None:
    registry = commands.CommandRegistry(testing.FakeRESTClient())

    for thing in (
        built(**{name: value}),
        type("Wrong", (Ban,), {name: value})(),
    ):
        with pytest.raises(
            errors.CommandError, match=f"{name} must be True or False"
        ):
            registry.add(thing)


@pytest.mark.parametrize(
    ("name", "advice"),
    [("guild_only", r"checks=\[hooks"), ("nsfw", "only for a command")],
)
def test_a_button_has_no_such_switch(name, advice) -> None:
    buttons = components.ComponentRegistry(testing.FakeRESTClient())

    for base in (Yes, Why, Reason):
        wrong = type("Wrong", (base,), {name: True})()
        with pytest.raises(
            errors.ComponentError, match=f"no setting {name}. .*{advice}"
        ):
            buttons.add(wrong)
    with pytest.raises(errors.CommandError, match=advice):

        @components.button("yes", "Yes", components.Empty, **{name: True})
        async def yes(context, state) -> None: ...


def test_a_field_of_a_form_can_have_any_name() -> None:
    class Search(Reason):
        nsfw = components.CheckField("Also for adults")

    buttons = components.ComponentRegistry(testing.FakeRESTClient())
    buttons.add(Search())


# What Discord knows, and Phobos does not read.


@pytest.mark.parametrize(
    ("name", "value", "advice"),
    [
        ("default_member_permissions", BAN, "Use needs, such as"),
        ("default_permission", False, "Use needs, such as"),
        ("contexts", IN_SERVERS, "guild_only = True"),
        ("dm_permission", False, "guild_only = True"),
        ("integration_types", (0,), "Only to_model"),
    ],
)
def test_a_setting_that_nobody_reads_is_refused(name, value, advice) -> None:
    registry = commands.CommandRegistry(testing.FakeRESTClient())

    class Late(Ban):
        def __init__(self) -> None:
            setattr(self, name, value)

    late = Ban()
    vars(late)[name] = value
    for thing in (
        type("Wrong", (Ban,), {name: value})(),
        type("Child", (type("Parent", (Ban,), {name: value}),), {})(),
        type("Mods", (commands.Group,), {name: value})("m", "M", [Ban()]),
        late,
        Late(),
    ):
        with pytest.raises(errors.CommandError) as caught:
            registry.add(thing)
        assert f"Phobos does not read {name!r}" in str(caught.value)
        assert advice in str(caught.value)
    # In a decorator, it was always an error. Now it has the advice.
    with pytest.raises(errors.CommandError, match=f"no setting {name!r}"):
        built(**{name: value})
    with pytest.raises(errors.CommandError, match=advice):
        built(**{name: value})


class ReadsIt(Ban):
    """An older program, with a `to_model` that reads its attributes."""

    default_member_permissions = BAN
    contexts = IN_SERVERS

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        assert model is not None
        return models.replace(
            model,
            default_member_permissions=self.default_member_permissions,
            contexts=self.contexts,
        )


class UsesOtherNames(Ban):
    """Has names of Discord that limit nobody."""

    choices = ("a", "b")
    max_length = 5


class SetsNothing(Ban):
    contexts = None
    integration_types = commands.string("Pick one", default="a")
    """An option can have any name."""


def test_a_class_that_reads_it_keeps_working() -> None:
    registry = commands.CommandRegistry(testing.FakeRESTClient())

    remove = registry.add(ReadsIt())
    (model,) = registry.payload()
    assert model.default_member_permissions == BAN
    assert model.contexts == IN_SERVERS
    remove()
    for kind in (UsesOtherNames, SetsNothing):
        registry.add(kind())()
