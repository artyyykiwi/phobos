"""A group keeps what its author wrote, or says so at once."""

from collections.abc import AsyncGenerator, AsyncIterator
import json
from typing import Any, override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import restful

Permissions = permissions.Permissions
APP = 9


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client:
        yield client


@pytest.fixture
def registry(rest) -> commands.CommandRegistry:
    return commands.CommandRegistry(rest)


@pytest.fixture
def ada(discord) -> fake_discord.FakePerson:
    """Somebody without any permission."""
    return fake_discord.FakePerson(discord)


async def use(registry, rest, person, raw_of) -> Any:
    """Uploads the commands, uses one, and returns Discord's answer."""
    await rest.set_commands(APP, registry.payload())
    event = events.decode(
        "INTERACTION_CREATE", json.dumps(raw_of(person)).encode()
    )
    await registry.handle(event)
    return person.answer


class Ban(commands.Command):
    name = "ban"
    description = "Ban somebody"

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("BANNED")


# A group as a class.


class Admin(commands.Group):
    """Somebody who likes classes writes the check here."""

    checks = (hooks.Needs(Permissions.BAN_MEMBERS),)


class LongAdmin(Admin):
    def __init__(self) -> None:
        super().__init__("admin", "For moderators", [Ban()])


@pytest.mark.parametrize(
    "make", [lambda: Admin("admin", "For moderators", [Ban()]), LongAdmin]
)
async def test_the_checks_in_the_class_of_a_group_count(
    registry, rest, discord, ada, make
) -> None:
    registry.add(make())
    boss = fake_discord.FakePerson(
        discord, permissions=int(Permissions.BAN_MEMBERS)
    )

    for person, text in (
        (ada, "You need these permissions: Ban Members."),
        (boss, "BANNED"),
    ):
        answer = await use(
            registry, rest, person, lambda who: who.use("admin ban")
        )
        assert answer["message"]["content"] == text


async def test_the_hooks_in_the_class_of_a_group_count(
    registry, rest, ada
) -> None:
    log: list[str] = []

    @hooks.hook
    async def note(context: interactions.Context) -> AsyncGenerator[None]:
        log.append("before")
        yield
        log.append("after")

    class Noted(commands.Group):
        hooks = (note,)

    registry.add(Noted("admin", "For moderators", [Ban()]))
    await use(registry, rest, ada, lambda who: who.use("admin ban"))

    assert log == ["before", "after"]


async def test_an_argument_wins_over_the_class_of_a_group(
    registry, rest, ada
) -> None:
    async def nobody(context: interactions.Context) -> None:
        raise errors.CheckFailedError("Never.")

    registry.add(Admin("admin", "Closed", [Ban()], checks=[nobody]))
    registry.add(Admin("open", "For everybody", [Ban()], checks=[]))

    for path, text in (("admin ban", "Never."), ("open ban", "BANNED")):
        answer = await use(
            registry, rest, ada, lambda who, path=path: who.use(path)
        )
        assert answer["message"]["content"] == text


def test_ephemeral_on_a_group_is_refused(registry) -> None:
    class Secret(commands.Group):
        ephemeral = True

    late = commands.Group("late", "Late", [Ban()])
    vars(late)["ephemeral"] = True
    around = commands.Group("around", "Around")

    for group in (Secret("secret", "Secret", [Ban()]), late):
        for holder in (registry, around):
            with pytest.raises(
                errors.CommandError, match="a group has no ephemeral"
            ):
                holder.add(group)
    assert registry.payload() == []


async def apologize(
    self: commands.Group, context: interactions.Context, error: Exception
) -> None:
    """Would answer after an error, if a group had this."""


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("slash", False),
        ("chat", False),
        ("aliases", ("m",)),
        ("on_error", apologize),
    ],
)
def test_what_only_a_command_can_have_is_refused_on_a_group(
    registry, setting, value
) -> None:
    group = type("Mods", (commands.Group,), {setting: value})

    with pytest.raises(
        errors.CommandError, match=f"mods.*: a group has no {setting},"
    ):
        registry.add(group("mods", "Moderation", [Ban()]))


# What a command in a group sends to Discord.


class Purge(Ban):
    """Changes what goes to Discord, as the guide shows it."""

    name = "purge"

    def __init__(self, **changes: object) -> None:
        self.changes = changes

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        assert model is not None
        return models.replace(model, **self.changes)


class Mod(commands.Group):
    """A group that does the same."""

    def __init__(
        self, *content: commands.AnyCommand, **changes: object
    ) -> None:
        super().__init__("mod", "Moderation", content)
        self.changes = changes

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        return model and models.replace(model, **self.changes)


async def test_a_command_in_a_group_keeps_its_other_languages(
    registry, rest, discord
) -> None:
    german: dict[str, Any] = {
        "name_localizations": {models.Locale.GERMAN: "leeren"},
        "description_localizations": {models.Locale.GERMAN: "Alles weg"},
    }
    inner = Mod(Purge(**german), **german)
    registry.add(commands.Group("all", "All", [Purge(**german), inner]))

    await rest.set_commands(APP, registry.payload())

    (group,) = discord.commands
    first, second = group["options"]
    for option in (first, second, *second["options"]):
        assert option["name_localizations"] == {"de": "leeren"}
        assert option["description_localizations"] == {"de": "Alles weg"}


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("default_member_permissions", Permissions.MANAGE_MESSAGES),
        ("default_member_permissions", Permissions(0)),
        ("contexts", (models.InteractionContextType.GUILD,)),
        (
            "integration_types",
            (models.ApplicationIntegrationType.USER_INSTALL,),
        ),
        ("nsfw", True),
        ("dm_permission", False),
        ("default_permission", False),
    ],
)
def test_what_discord_knows_only_for_a_whole_group_is_refused_inside(
    registry, setting, value
) -> None:
    changes = {setting: value}
    inside = commands.Group("a", "A", [Purge(**changes)])
    deeper = commands.Group("a", "A", [Mod(Ban(), **changes)])

    for group, owner in ((inside, "Purge"), (deeper, "Group('mod')")):
        with pytest.raises(errors.CommandError) as caught:
            registry.add(group)
        assert str(caught.value) == (
            f"{owner}: Discord knows {setting} only for a whole group, and "
            "not for a part of it. Set it in to_model of the group around it."
        )
    # A command that comes later is found before the upload.
    late = commands.Group("late", "Late")
    remove = registry.add(late)
    late.add(Purge(**changes))
    with pytest.raises(errors.CommandError, match=setting):
        registry.payload()
    remove()

    # Alone, and for the whole group, all of them are fine.
    registry.add(Purge(**changes))
    registry.add(Mod(Ban(), **changes))
    for model in registry.payload():
        assert getattr(model, setting) == value
