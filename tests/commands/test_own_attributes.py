"""An attribute that the code of a class reads itself is no mistake."""

from collections.abc import Mapping, Sequence
import types
from typing import override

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
NOTHING = P(0)
OWNER = 5
NO = "You may not use this."


def add(usable: commands.AnyCommand | components.Component) -> None:
    """Does what a bot does before it starts."""
    rest = testing.FakeRESTClient()
    if isinstance(usable, components.Component):
        components.ComponentRegistry(rest).add(usable)
    else:
        commands.CommandRegistry(rest).add(usable)


async def use(
    usable: commands.AnyCommand, allowed: permissions.Permissions = NOTHING
) -> str:
    """Lets somebody use a command, and returns what they read."""
    add(usable)
    context = testing.FakeContext(allowed=allowed)
    (answer,) = await testing.run(usable, context)
    return answer.content


class Work(commands.Command):
    """A command that answers."""

    name = "work"
    description = "Do it"

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("Done.")


class Guarded(Work):
    """Reads its attributes in a check that it wrote itself."""

    required_permissions = NOTHING
    owner_only = False
    dm_permission = True
    only_for = 0

    def __init__(self) -> None:
        self.checks = (self.may_use,)

    async def may_use(self, context: interactions.Context) -> bool:
        if self.owner_only and context.user.id != OWNER:
            return False
        if self.only_for not in {0, context.user.id}:
            return False
        if context.guild_id is None and not self.dm_permission:
            return False
        have = await context.fetch_permissions()
        return have.allows(self.required_permissions)


async def test_a_check_can_read_what_its_class_asks_for() -> None:
    class Ban(Guarded):
        required_permissions = BAN

    assert await use(Ban(), allowed=BAN) == "Done."
    assert await use(Ban()) == NO


async def test_a_name_close_to_one_of_phobos_can_be_your_own() -> None:
    class Ban(Work):
        need = BAN

        def __init__(self) -> None:
            self.checks = (self.may_use,)

        async def may_use(self, context: interactions.Context) -> bool:
            return (await context.fetch_permissions()).allows(self.need)

    class Mistyped(Work):
        need = BAN

    assert await use(Ban(), allowed=BAN) == "Done."
    assert await use(Ban()) == NO
    with pytest.raises(errors.CommandError, match="Did you mean needs"):
        add(Mistyped())


async def test_a_check_can_read_a_switch() -> None:
    class Stop(Guarded):
        owner_only = True

    class ForAda(Guarded):
        only_for = OWNER

    class InServers(Guarded):
        dm_permission = False

    assert await use(Stop()) == NO
    assert await use(ForAda()) == NO
    assert await use(InServers()) == "Done."


async def test_a_command_can_read_permissions_for_its_work() -> None:
    class Invite(Work):
        permissions = P.SEND_MESSAGES | P.EMBED_LINKS
        contexts = ("guild",)

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(f"{self.permissions:d} {self.contexts[0]}")

    assert await use(Invite()) == "18432 guild"


async def test_a_command_can_call_its_cooldown_itself() -> None:
    class Daily(Work):
        def __init__(self) -> None:
            self.cooldown = hooks.Cooldown(1, seconds=60)

        @override
        async def run(self, context: interactions.Context) -> None:
            await self.cooldown(context)
            await context.respond("5 coins")

    daily, ada = Daily(), testing.FakeContext()
    add(daily)
    (first,) = await testing.run(daily, ada)
    (second,) = await testing.run(daily, ada)

    assert first.content == "5 coins"
    assert "again" in second.content


class Docs(components.Button):
    """Reads names that Discord has for buttons too."""

    name = "docs"
    label = "Docs"
    url = "https://docs.example"
    disabled = False

    @override
    async def click(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        def find_text() -> str:
            return "closed" if self.disabled else self.url

        await context.respond(find_text())


class Pick(components.Menu):
    """Has a table of its own."""

    name = "pick"
    choices = ("tea", "milk")
    options: Mapping[str, int] = types.MappingProxyType({"tea": 2, "milk": 1})

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        price = 0
        for value in values:
            # Newer Pythons load `price` and `self` in one step.
            price = max(price, self.options[value])
        await context.respond(str(price))


async def test_a_button_and_a_menu_can_read_their_own_names() -> None:
    add(Docs())
    add(Pick())

    (link,) = await testing.click(Docs())
    (price,) = await testing.pick(Pick(), picked=["tea"])

    assert (link.content, price.content) == ("https://docs.example", "2")


class ReadsOthers(Work):
    """Reads the same names, but never from itself."""

    permissions = BAN

    @override
    async def run(self, context: interactions.Context) -> None:
        member = context.member
        assert member is not None
        assert permissions.Permissions(0) is not member.permissions
        await context.respond(str(context.member and member.permissions))

    @staticmethod
    def find(member: models.Member) -> object:
        """The first parameter of this one is no command."""
        return member.permissions


class Sets(Work):
    """Only writes it down."""

    def __init__(self) -> None:
        self.permissions = BAN


class Inside(Work):
    """Reads it from what it holds."""

    permissions = BAN
    other = Guarded()

    @override
    async def run(self, context: interactions.Context) -> None:
        assert context.member is not None
        await context.respond(str(self.other.permissions))


async def read_outside(command: ReadsOthers) -> object:
    """Nobody can know that this one gets the command."""
    return command.permissions


@pytest.mark.parametrize("kind", [ReadsOthers, Sets, Inside])
def test_the_same_name_of_something_else_does_not_count(kind) -> None:
    with pytest.raises(errors.CommandError, match="not read 'permissions'"):
        add(kind())
