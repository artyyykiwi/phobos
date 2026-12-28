"""A guard that Phobos does not read is an error, and never silence."""

from collections.abc import Callable, Sequence
import functools
from typing import Any, override

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import testing

P = permissions.Permissions
BAN = P.BAN_MEMBERS
OWNER = 5
IN_SERVERS = (models.InteractionContextType.GUILD,)


class Ban(commands.Command):
    name = "ban"
    description = "Ban somebody"

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("BANNED")


class BanPerson(commands.UserCommand):
    name = "Ban"

    @override
    async def run(
        self, context: interactions.Context, target: models.User, /
    ) -> None: ...


class Yes(components.Button):
    name = "yes"
    label = "Yes"

    @override
    async def click(
        self, context: interactions.Context, state: components.Empty
    ) -> None: ...


class Why(components.Menu):
    name = "why"
    choices = ("Spam", "Other")

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None: ...


class Reason(components.Form):
    name = "reason"
    title = "Why?"
    text = components.TextField("Why?")

    @override
    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None: ...


class Bans(components.Pages):
    name = "bans"

    @override
    async def count(self) -> int:
        return 1

    @override
    async def show(self, number: int) -> str:
        return "Nobody"


class Search(components.StatefulPages[components.Empty]):
    name = "search"
    state_type = components.Empty

    @override
    async def count(self, state: components.Empty) -> int:
        return 1

    @override
    async def show(self, state: components.Empty, number: int) -> str:
        return "Nothing"


KINDS = [Ban, BanPerson, commands.Group, Yes, Why, Reason, Bans, Search]


def add(kind: type, *, late: bool = False, **attributes: object) -> None:
    """Adds an object of a class that has these attributes too.

    Args:
        kind: The class.
        late: Whether `__init__` sets them.
        **attributes: What somebody wrote.
    """

    def begin(self, *given: object) -> None:
        super(made, self).__init__(*given)
        vars(self).update(attributes)

    inside = {"__init__": begin} if late else attributes
    made: Any = type("Mine", (kind,), inside)
    rest = testing.FakeRESTClient()
    if issubclass(kind, commands.Group):
        commands.CommandRegistry(rest).add(made("mod", "Mods", [Ban()]))
    elif issubclass(kind, commands.AnyCommand):
        commands.CommandRegistry(rest).add(made())
    else:
        components.ComponentRegistry(rest).add(made())


async def is_boss(context: interactions.Context) -> bool:
    return context.user.id == OWNER


class IsBoss:
    async def __call__(self, context: interactions.Context) -> bool:
        return context.user.id == OWNER


async def has_role(number: int, context: interactions.Context) -> None: ...


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("roles", hooks.HasRole(7)),
        ("cooldown", hooks.Cooldown(1, seconds=60)),
        ("only_mods", hooks.Needs(BAN)),
        ("bot_rights", hooks.BotNeeds(BAN)),
        ("server_only", hooks.guild_only),
        ("guards", [hooks.OnlyFor(OWNER)]),
        ("guards", (is_boss, hooks.OnlyFor(OWNER))),
    ],
)
def test_a_check_under_another_name_is_refused(
    kind, name, value, late
) -> None:
    with pytest.raises(errors.CommandError) as caught:
        add(kind, late=late, **{name: value})
    text = str(caught.value)
    assert f"Phobos does not read {name!r}" in text
    assert "checks = [...]" in text


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "value",
    [
        hooks.OnlyFor(OWNER),
        IsBoss(),
        functools.partial(has_role, 7),
        is_boss,
        hooks.guild_only,
        [is_boss],
    ],
)
def test_check_is_no_place_for_a_check(kind, value) -> None:
    with pytest.raises(errors.CommandError, match="Did you mean checks"):
        add(kind, check=value)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("permissions", BAN),
        ("permission", BAN | P.KICK_MEMBERS),
        ("permissions", [BAN, P.KICK_MEMBERS]),
        ("permissions", ["BAN_MEMBERS"]),
        ("permissions", "ban_members"),
        ("required_permissions", BAN),
        ("default_permissions", BAN),
        ("user_permissions", BAN),
        ("userPermissions", BAN),
        ("perms", BAN),
        ("requires", BAN),
        ("needed", BAN),
    ],
)
def test_a_permission_under_another_name_is_refused(
    kind, name, value, late
) -> None:
    with pytest.raises(errors.CommandError) as caught:
        add(kind, late=late, **{name: value})
    text = str(caught.value)
    assert f"Phobos does not read {name!r}" in text
    assert "needs = permissions.Permissions.BAN_MEMBERS" in text


@pytest.mark.parametrize("kind", KINDS)
def test_owner_only_is_refused_with_the_line_to_write(kind) -> None:
    with pytest.raises(errors.CommandError, match=r"hooks\.OnlyFor\(YOUR_ID"):
        add(kind, owner_only=True)
    add(kind, owner_only=False)


@pytest.mark.parametrize("value", [OWNER, [OWNER], (1, 2), "5"])
def test_only_for_belongs_to_a_button_and_not_to_a_command(value) -> None:
    for kind in (Ban, BanPerson, commands.Group):
        with pytest.raises(errors.CommandError, match=r"hooks\.OnlyFor\("):
            add(kind, only_for=value)
        add(kind, only_for="beginners")


SLOW = hooks.Cooldown(1, seconds=60)
NEEDS = hooks.Needs(BAN)
MINE: list[dict[str, object]] = [
    # It is in `checks` too, so it works.
    {"cooldown": SLOW, "checks": (SLOW,)},
    {"check": SLOW, "checks": [SLOW]},
    {"guards": (SLOW, NEEDS), "checks": (NEEDS, is_boss, SLOW)},
    {"guards": (is_boss, SLOW), "checks": [is_boss, SLOW]},
    {"need": BAN, "checks": (hooks.Needs(BAN),)},
    {"need": BAN, "checks": (hooks.Needs(BAN | P.KICK_MEMBERS),)},
    {"need": [BAN], "checks": (hooks.Needs(BAN),)},
    {"need": BAN, "needs": BAN},
    {"permissions": BAN, "needs": BAN},
    {"permissions": "BAN_MEMBERS", "needs": BAN},
    {"required_permissions": BAN, "checks": [hooks.Needs(BAN)]},
    {"bot_permissions": BAN, "checks": [hooks.BotNeeds(BAN)]},
    # The class keeps it for itself.
    {"_cooldown": SLOW, "_permissions": BAN, "_checks": [SLOW]},
    # It is something else.
    {"MODERATOR": BAN, "MOD_PERMISSIONS": BAN},
    {"speaker": P.SPEAK, "grants": [P.SPEAK, P.CONNECT]},
    {"permissions": ("editor", "admin"), "permission_level": 3},
    {"permissions": {"editor": 1}, "permission": None, "perms": ()},
    {"roles_to_give": [7, 8], "cooldown_text": "Wait!", "cooldown": 30},
    {"slow": hooks.Limit(1)},
]


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("attributes", MINE, ids=str)
def test_what_is_used_or_means_something_else_is_fine(
    kind, attributes, late
) -> None:
    add(kind, late=late, **attributes)


@pytest.mark.parametrize(
    "attributes",
    [
        {"need": BAN, "checks": (hooks.Needs(P.KICK_MEMBERS),)},
        {"need": BAN | P.KICK_MEMBERS, "checks": (hooks.Needs(BAN),)},
        {"need": [BAN, P.KICK_MEMBERS], "checks": (hooks.Needs(BAN),)},
        # This asks what the bot may do, and lets every person in.
        {"need": BAN, "checks": (hooks.BotNeeds(BAN),)},
        {"permissions": BAN, "checks": (hooks.BotNeeds(BAN),)},
        {"need": BAN, "needs": P.KICK_MEMBERS},
        {"need": P(0), "checks": (hooks.Needs(BAN),)},
        {"need": BAN, "checks": ()},
        {"cooldown": SLOW, "checks": (NEEDS,)},
        {"guards": [SLOW, NEEDS], "checks": (NEEDS,)},
        {"check": (), "checks": ()},
        {"check": hooks.OnlyFor(OWNER), "checks": hooks.OnlyFor(OWNER)},
    ],
    ids=str,
)
def test_what_is_used_only_in_part_is_refused(attributes) -> None:
    for kind in KINDS:
        with pytest.raises(errors.CommandError):
            add(kind, **attributes)


def test_a_child_that_drops_the_checks_of_its_parent_is_refused() -> None:
    class Guarded(Ban):
        guard = hooks.Needs(BAN)
        checks: Sequence[hooks.Check] = (guard,)

    add(Guarded)
    with pytest.raises(errors.CommandError, match="does not read 'guard'"):
        add(Guarded, checks=(SLOW,))
    # Somebody took it away, and did not forget it.
    add(Guarded, checks=(), guard=None)


class ReadsIt(Ban):
    """An older program, with a `to_model` that reads its attribute."""

    required_permissions = BAN

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        assert model is not None
        return models.replace(
            model, default_member_permissions=self.required_permissions
        )


def test_a_class_that_gives_it_to_discord_keeps_working() -> None:
    add(ReadsIt)
    # But no model runs a check.
    with pytest.raises(errors.CommandError, match="does not read 'guard'"):
        add(ReadsIt, guard=NEEDS)
    with pytest.raises(errors.CommandError, match=r"hooks\.OnlyFor\("):
        add(ReadsIt, only_for=OWNER)


def test_a_method_can_have_any_name() -> None:
    class Checking(Ban):
        async def check(self, context: interactions.Context) -> bool:
            return True

        async def permissions(self) -> None: ...

        @property
        def cooldown(self) -> hooks.Cooldown:
            return SLOW

    add(Checking)


# Names of Discord that a class uses for something of its own.


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("contexts", {}),
        ("contexts", {7: ["why?"]}),
        ("contexts", []),
        ("contexts", ["work", "home"]),
        ("contexts", [1100000000000000000]),
        ("integration_types", {"github": 1}),
        ("dm_permission", {}),
        ("default_member_permissions", {"mods": BAN}),
    ],
)
def test_a_name_of_discord_with_something_of_your_own(
    name, value, late
) -> None:
    for kind in (Ban, commands.Group):
        add(kind, late=late, **{name: value})


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("contexts", IN_SERVERS),
        ("contexts", list(IN_SERVERS)),
        ("contexts", {0}),
        ("contexts", models.InteractionContextType.GUILD),
        ("contexts", "guild"),
        ("contexts", ["GUILD"]),
        ("integration_types", [1]),
        ("dm_permission", False),
        ("default_member_permissions", "8"),
        ("default_member_permissions", 8),
        ("default_member_permissions", 0),
        ("default_member_permissions", [BAN]),
        ("default_member_permissions", "BAN_MEMBERS"),
    ],
)
def test_a_name_of_discord_that_means_the_same_stays_refused(
    name, value, late
) -> None:
    for kind in (Ban, commands.Group):
        with pytest.raises(errors.CommandError, match=f"not read {name!r}"):
            add(kind, late=late, **{name: value})


async def test_a_command_with_its_own_contexts_runs() -> None:
    class Ask(Ban):
        def __init__(self) -> None:
            self.contexts: dict[int, int] = {}

        @override
        async def run(self, context: interactions.Context) -> None:
            asked = self.contexts.get(context.user.id, 0) + 1
            self.contexts[context.user.id] = asked
            await context.respond(f"Question {asked}")

    ask, ada = Ask(), testing.FakeContext()

    for text in ("Question 1", "Question 2"):
        (answer,) = await testing.run(ask, ada)
        assert answer.content == text


# The words of other libraries, in a decorator.


async def work(context: interactions.Context) -> None:
    """Do it."""


STYLES: list[Callable[..., object]] = [
    lambda **settings: commands.command(**settings)(work),
    lambda **settings: commands.FunctionCommand(work, **settings),
    lambda **settings: commands.Group("a", "A").command(**settings)(work),
    lambda **settings: components.button("yes", "Yes", **settings)(work),
]


@pytest.mark.parametrize("make", STYLES)
@pytest.mark.parametrize(
    ("name", "advice"),
    [
        ("permissions", "Use needs, such as needs = permissions.Permissions"),
        ("permission", "Use needs"),
        ("required_permissions", "Use needs"),
        ("bot_permissions", "Write checks = [hooks.BotNeeds(...)]"),
        ("cooldown", "Write checks = [hooks.Cooldown(1, seconds=30)]"),
        ("owner_only", "Write checks = [hooks.OnlyFor(YOUR_ID)]"),
    ],
)
def test_a_word_of_another_library_gets_advice(make, name, advice) -> None:
    with pytest.raises(errors.CommandError) as caught:
        make(**{name: 1})
    assert f"work: there is no setting {name!r}. {advice}" in str(caught.value)


@pytest.mark.parametrize(
    ("name", "advice"),
    [
        ("only_for", "hooks.OnlyFor(YOUR_ID)"),
        ("guild_ids", "for all servers"),
        ("guilds", "for all servers"),
        ("guild_ids", "rest.bulk_overwrite_guild_application_commands"),
        ("autocomplete", '.suggests("name of the option")'),
    ],
)
def test_some_words_are_only_for_commands(name, advice) -> None:
    for make in STYLES[:3]:
        with pytest.raises(errors.CommandError) as caught:
            make(**{name: 1})
        assert advice in str(caught.value)


def test_any_other_word_gets_the_whole_list() -> None:
    of_a_command = (
        "It can have aliases, chat, checks, ephemeral, guild_only, hooks, "
        "needs, nsfw, options and slash."
    )
    for make, name, text in (
        (STYLES[0], "hidden", f"no setting 'hidden'. {of_a_command}"),
        (STYLES[0], "check", f"Did you mean checks? {of_a_command}"),
        (
            STYLES[3],
            "hidden",
            "It can have checks, ephemeral, hooks and needs.",
        ),
    ):
        with pytest.raises(errors.CommandError) as caught:
            make(**{name: 1})
        assert str(caught.value).endswith(text)
