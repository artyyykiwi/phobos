"""Whoever may not use a group in chat does not hear what is in it."""

from collections.abc import AsyncGenerator, AsyncIterator
import contextlib
from typing import Any, override

import pytest

from commands import stages
from phobos import bot
from phobos import commands
from phobos import hooks
from phobos import interactions
from phobos import permissions

P = permissions.Permissions
BAN = P.BAN_MEMBERS
NOT_ALLOWED = "You need these permissions: Ban Members."
ONLY_IN_SERVERS = "This only works in a server."
NOT_FOR_YOU = "This is not for you."
ONLY_FOR_ADULTS = "This only works in an age-restricted channel."
NAMES = "`!mod` needs one of these after it: shadowban."
USAGE = "`who` is missing. Usage: `!mod shadowban <who>`"


@pytest.fixture
async def stage() -> AsyncIterator[stages.Stage]:
    async with stages.open_stage() as stage:
        stage.discord.add_channel(5)
        yield stage


class Shadowban(commands.Command):
    name = "shadowban"
    description = "Hide what somebody writes"
    who = commands.string("Who")

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("DONE")


def fill(group: commands.Group) -> commands.Group:
    group.add(Shadowban())
    return group


def by_method(stage: stages.Stage, **settings: Any) -> None:
    fill(stage.registry.group("mod", "Mods", **settings))


def by_object(stage: stages.Stage, **settings: Any) -> None:
    stage.registry.add(commands.Group("mod", "M", [Shadowban()], **settings))


def by_class(stage: stages.Stage, **settings: Any) -> None:
    kind: Any = type("Mod", (commands.Group,), settings)
    stage.registry.add(fill(kind("mod", "Mods")))


def around_it(stage: stages.Stage, **settings: Any) -> None:
    """Puts the guard on an outer group."""
    outer = stage.registry.group("all", "All", **settings)
    outer.add(commands.Group("mod", "Mods", [Shadowban()]))


@pytest.mark.parametrize("add", [by_method, by_object, by_class, around_it])
@pytest.mark.parametrize(
    ("settings", "refusal"),
    [
        ({"needs": BAN}, NOT_ALLOWED),
        ({"checks": [hooks.OnlyFor(1)]}, NOT_FOR_YOU),
        ({"checks": [hooks.HasRole(7)]}, "You need the role: <@&7>."),
        ({"nsfw": True}, ONLY_FOR_ADULTS),
    ],
)
async def test_a_closed_group_says_neither_names_nor_usage(
    stage, add, settings, refusal
) -> None:
    add(stage, **settings)
    start = "!all mod" if add is around_it else "!mod"

    for text in ("", " what", " shadowban", ' shadowban "x'):
        assert await stage.say(stage.ada, start + text) == [refusal]


async def test_guild_only_closes_it_in_a_direct_message(stage) -> None:
    by_method(stage, guild_only=True)

    for text in ("!mod", "!mod shadowban"):
        assert await stage.say(stage.stranger, text) == [ONLY_IN_SERVERS]
    assert await stage.say(stage.ada, "!mod") == [NAMES]
    assert await stage.say(stage.ada, "!mod shadowban") == [USAGE]


async def test_whoever_may_use_it_still_reads_all_of_it(stage) -> None:
    by_method(stage, needs=BAN, nsfw=True, checks=[hooks.guild_only])
    stage.discord.places[5]["nsfw"] = True

    assert await stage.say(stage.boss, "!mod") == [NAMES]
    assert await stage.say(stage.boss, "!mod shadowban") == [USAGE]
    assert await stage.say(stage.boss, "!mod shadowban eve") == ["DONE"]


async def test_the_checks_of_the_bot_and_a_plugin_come_first_too(
    stage,
) -> None:
    banned = hooks.OnlyFor(1)
    app = bot.Bot("token", checks=[banned])
    fill(app.group("mod", "Mods"))
    of_the_bot = app.commands
    of_a_plugin = commands.CommandRegistry(stage.rest)
    of_a_plugin.add(
        commands.Group("mod", "Mods", [Shadowban()]), checks=[banned]
    )

    for registry in (of_the_bot, of_a_plugin):
        stage.registry = registry
        for text in ("!mod", "!mod shadowban"):
            assert await stage.say(stage.ada, text) == [NOT_FOR_YOU]


async def test_a_command_says_no_usage_either(stage) -> None:
    class Closed(Shadowban):
        needs = BAN

    stage.registry.add(Closed())

    assert await stage.say(stage.ada, "!shadowban") == [NOT_ALLOWED]
    (text,) = await stage.say(stage.boss, "!shadowban")
    assert text.startswith("`who` is missing.")


async def test_a_mistake_starts_no_cooldown_and_a_use_starts_one(
    stage,
) -> None:
    by_method(stage, checks=[hooks.Cooldown(1, seconds=600)])

    for _ in range(3):
        assert await stage.say(stage.ada, "!mod") == [NAMES]
        assert await stage.say(stage.ada, "!mod shadowban") == [USAGE]
    assert await stage.say(stage.ada, "!mod shadowban eve") == ["DONE"]
    (text,) = await stage.say(stage.ada, "!mod shadowban eve")
    assert text.startswith("Try again in ")


async def test_one_use_asks_each_check_only_once(stage) -> None:
    asked: list[str] = []

    async def note(context: interactions.Context) -> None:
        asked.append("asked")

    by_method(stage, checks=[note])

    for text in ("!mod", "!mod shadowban", "!mod shadowban eve"):
        await stage.say(stage.ada, text)
        assert asked == ["asked"]
        asked.clear()


async def test_a_check_that_fails_opens_nothing(stage, caplog) -> None:
    async def broken(context: interactions.Context) -> None:
        raise LookupError

    by_method(stage, checks=[broken])

    for text in ("!mod", "!mod shadowban"):
        assert await stage.say(stage.ada, text) == ["Something went wrong."]
    assert "!mod failed" in caplog.text


async def test_a_group_of_a_plugin_that_is_off_here_stays_silent_about_it(
    stage,
) -> None:
    stage.registry.add(
        commands.Group("mod", "Mods", [Shadowban()]),
        checks=[hooks.OnlyFor(1)],
        is_enabled=lambda server: False,
    )

    for text in ("!mod", "!mod shadowban"):
        assert await stage.say(stage.ada, text) == [
            "This is turned off in this server."
        ]


async def test_a_check_of_a_plugin_runs_while_the_plugin_is_open(
    stage,
) -> None:
    notes: list[str] = []

    class Plugin:
        """What a plugin puts around all of its work."""

        @contextlib.asynccontextmanager
        async def track(
            self, context: interactions.Context
        ) -> AsyncGenerator[None]:
            notes.append("opens")
            yield
            notes.append("closes")

        @contextlib.asynccontextmanager
        async def hold(self) -> AsyncGenerator[None]:
            yield

    async def ask(context: interactions.Context) -> None:
        notes.append("check")

    stage.registry.add(
        commands.Group("mod", "Mods", [Shadowban()]),
        checks=[ask],
        tracker=Plugin(),
    )

    for text, answer in (("!mod", NAMES), ("!mod shadowban", USAGE)):
        assert await stage.say(stage.ada, text) == [answer]
        assert notes == ["opens", "check", "closes"]
        notes.clear()


def test_what_find_group_returns_has_the_guards(stage) -> None:
    check, hook = hooks.OnlyFor(1), hooks.Limit(1)
    outer = stage.registry.group("all", "All", checks=[check], needs=BAN)
    fill(outer.group("mod", "Mods", hooks=[hook]))

    found = stage.registry.find_group(["all", "mod", "what"])

    assert found is not None
    assert (found.path, found.names) == (("all", "mod"), ("shadowban",))
    assert found.is_nsfw is False
    assert check in found.checks
    assert [type(each) for each in found.checks].count(hooks.Needs) == 1
    assert found.hooks == (hook,)
