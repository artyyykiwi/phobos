"""The ready checks refuse the right people, and never open by mistake."""

import asyncio
from collections.abc import AsyncIterator
import gc
import json
from typing import override
import warnings

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import restful
from phobos import testing
from phobos.hooks import surroundings

P = permissions.Permissions
HERE = 5
PILOT, CAPTAIN = 11, 12


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


def shop(rest=None, **settings) -> commands.CommandRegistry:
    """Returns a registry with one command, `buy`."""
    registry = commands.CommandRegistry(rest or testing.FakeRESTClient())

    @registry.command(**settings)
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        await context.respond("Thanks")

    return registry


async def use(check, context) -> str:
    """Runs a command with a check, and returns what the person reads."""
    context.start_again()
    registry = shop(checks=[check])
    await registry.run(registry.find(["buy"]), context, {})
    (answer,) = context.answers
    assert answer.is_private is (answer.content != "Thanks")
    return answer.content


def role(number: int) -> models.Role:
    return models.Role(id=models.Snowflake(number), position=1)


# `HasRole`.


async def test_one_of_the_roles_is_enough() -> None:
    both = hooks.HasRole(PILOT, CAPTAIN)

    for mine, text in (
        ([PILOT], "Thanks"),
        ([99, CAPTAIN], "Thanks"),
        ([99], "You need one of these: <@&11>, <@&12>."),
        ([], "You need one of these: <@&11>, <@&12>."),
    ):
        person = testing.FakeContext(roles=[role(one) for one in mine])
        assert await use(both, person) == text


async def test_one_role_is_named_alone_and_everything_is_no_role() -> None:
    boss = testing.FakeContext(allowed=~P(0), roles=[role(99)])

    text = await use(hooks.HasRole(PILOT), boss)

    assert text == "You need the role: <@&11>."


async def test_a_direct_message_has_no_roles() -> None:
    person = testing.FakeContext(guild_id=None)

    text = await use(hooks.HasRole(PILOT), person)

    assert text == "This only works in a server."


async def test_without_the_member_nobody_has_a_role() -> None:
    person = testing.FakeContext(roles=[role(PILOT)])
    person.member = None

    text = await use(hooks.HasRole(PILOT), person)

    assert text == "You need the role: <@&11>."


# `OnlyFor`.


async def test_only_for_some_people() -> None:
    ada, bob, eve = (
        models.User(id=models.Snowflake(number)) for number in (7, 8, 9)
    )
    check = hooks.OnlyFor(ada.id, 8)

    for place in ({}, {"guild_id": None}):
        read = [
            await use(check, testing.FakeContext(user=one, **place))
            for one in (ada, bob, eve)
        ]
        assert read == ["Thanks", "Thanks", "This is not for you."]


# `BotNeeds`.


async def test_the_bot_says_what_it_lacks() -> None:
    check = hooks.BotNeeds(P.BAN_MEMBERS | P.MANAGE_ROLES)

    for mine, text in (
        (P.BAN_MEMBERS | P.MANAGE_ROLES, "Thanks"),
        (P.ADMINISTRATOR, "Thanks"),
        (P.BAN_MEMBERS, "I need these permissions: Manage Roles."),
        (P(0), "I need these permissions: Ban Members, Manage Roles."),
    ):
        # What the person may do is another question.
        person = testing.FakeContext(allowed=~P(0), bot_allowed=mine)
        assert await use(check, person) == text


async def test_a_direct_message_has_a_few_rights_of_the_bot() -> None:
    person = testing.FakeContext(guild_id=None, bot_allowed=P.ATTACH_FILES)

    assert await use(hooks.BotNeeds(P.ATTACH_FILES), person) == "Thanks"
    text = await use(hooks.BotNeeds(P.BAN_MEMBERS), person)
    assert text == "This only works in a server."


@pytest.mark.parametrize(
    ("sent", "text"),
    [
        (str(int(P.BAN_MEMBERS)), "Thanks"),
        ("0", "I need these permissions: Ban Members."),
        (None, "I need these permissions: Ban Members."),
    ],
)
async def test_a_slash_command_brings_what_the_bot_may_do(
    discord, rest, sent, text
) -> None:
    registry = shop(rest, checks=[hooks.BotNeeds(P.BAN_MEMBERS)])
    await rest.set_commands(9, registry.payload())
    ada = fake_discord.FakePerson(discord, permissions=int(P.ADMINISTRATOR))
    raw = ada.use("buy")
    raw.pop("app_permissions", None)
    if sent is not None:
        raw["app_permissions"] = sent

    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    await registry.handle(event)

    assert ada.answer["message"]["content"] == text
    assert len(discord.calls) == 2  # The upload, and the answer.


# Mistakes are loud, and they come before the bot connects.


@pytest.mark.parametrize("kind", [hooks.HasRole, hooks.OnlyFor])
@pytest.mark.parametrize("ids", [(), ("11",), ([11, 12],), (11, None)])
def test_a_check_wants_ids(kind, ids) -> None:
    with pytest.raises(ValueError, match="wants one ID or more") as caught:
        kind(*ids)
    assert f"{kind.__name__}(1100000000000000000)" in str(caught.value)


@pytest.mark.parametrize("kind", [hooks.Needs, hooks.BotNeeds])
@pytest.mark.parametrize("needed", [P(0), 0, 4, "BAN_MEMBERS", None])
def test_a_check_wants_permissions(kind, needed) -> None:
    with pytest.raises(ValueError, match="at least one permission") as caught:
        kind(needed)
    assert str(caught.value).startswith(f"{kind.__name__}(...)")


# Every style, slash and chat.


class Leave(commands.Command):
    """Has its checks in the class."""

    name = "leave"
    description = "Leave the team"
    checks = (hooks.OnlyFor(7),)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("Bye")


@commands.command(checks=[hooks.HasRole(PILOT)])
async def join(context: interactions.Context) -> None:
    """Join."""
    await context.respond("Hello")


async def test_the_checks_work_for_every_style_and_in_chat() -> None:
    pilot = testing.FakeContext(roles=[role(PILOT)])
    seven = testing.FakeContext(user=models.User(id=models.Snowflake(7)))

    assert (await testing.run(join, pilot))[0].content == "Hello"
    assert await testing.say("!join", join, context=pilot) == ["Hello"]
    assert "<@&11>" in (await testing.run(join))[0].content
    assert (await testing.run(Leave(), seven))[0].content == "Bye"
    assert await testing.say("!leave", Leave()) == ["This is not for you."]


async def test_a_check_guards_a_button_too(discord, rest) -> None:
    @components.button(
        "buy", "Buy", components.Empty, checks=[hooks.HasRole(PILOT)]
    )
    async def buy(
        context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond("Thanks")

    registry = components.ComponentRegistry(rest)
    registry.add(buy)
    await rest.send(HERE, "Shop", components=[buy.build(components.Empty())])
    ada = fake_discord.FakePerson(discord, channel_id=HERE)

    for mine, text in (([], "You need the role: <@&11>."), (["11"], "Thanks")):
        raw = ada.press("Buy", discord.channels[HERE][-1])
        raw["member"]["roles"] = mine
        event = json.dumps(raw).encode()
        await registry.handle(events.decode("INTERACTION_CREATE", event))
        assert discord.channels[0][-1]["content"] == text


# A check that returns False.

REFUSED = "You may not use this."


@pytest.mark.parametrize("result", [False, 0, "", (), P(0)])
async def test_everything_false_refuses(result) -> None:
    async def is_owner(context: interactions.Context) -> object:
        return result

    assert await use(is_owner, testing.FakeContext()) == REFUSED


async def test_the_log_says_once_for_each_check_that_it_refused(
    caplog, monkeypatch
) -> None:
    monkeypatch.setattr(surroundings, "_noted", set())

    async def is_owner(context: interactions.Context) -> bool:
        return False

    async def is_open(context: interactions.Context) -> bool:
        return False

    caplog.set_level("INFO", logger="phobos.hooks")
    for check in (is_owner, is_open, is_owner, is_open):
        assert await use(check, testing.FakeContext()) == REFUSED

    assert [one.levelname for one in caplog.records] == ["INFO", "INFO"]
    assert "is_owner returned a false value" in caplog.records[0].message
    assert "is_open returned a false value" in caplog.records[1].message


@pytest.mark.parametrize("result", [None, True, 1, "yes"])
async def test_nothing_and_everything_true_passes(result) -> None:
    async def check(context: interactions.Context) -> object:
        return result

    assert await use(check, testing.FakeContext()) == "Thanks"


async def is_boss(context: interactions.Context) -> bool:
    return True


async def forgets_await(context: interactions.Context) -> object:
    return is_boss(context)


async def forgets_the_call(context: interactions.Context) -> object:
    return is_boss


async def returns_a_check(context: interactions.Context) -> object:
    return hooks.Needs(P.BAN_MEMBERS)


async def returns_a_task(context: interactions.Context) -> object:
    waiting = asyncio.get_running_loop().create_future()
    waiting.cancel()
    return waiting


@pytest.mark.parametrize(
    ("check", "advice"),
    [
        (forgets_await, "return await is_boss(...)"),
        (returns_a_task, "return await ..."),
        (forgets_the_call, "returned is_boss and did not call it"),
        (returns_a_check, "returned Needs and did not call it"),
    ],
)
async def test_an_answer_that_is_none_refuses_and_the_log_says_why(
    caplog, check, advice
) -> None:
    for _ in range(2):  # It is a mistake, so the log says it each time.
        with warnings.catch_warnings(record=True) as complaints:
            warnings.simplefilter("always")
            assert await use(check, testing.FakeContext()) == REFUSED
            gc.collect()
        # Python would complain here that nobody waited.
        assert complaints == []

    assert [one.levelname for one in caplog.records] == ["ERROR", "ERROR"]
    text = caplog.records[0].getMessage()
    assert text.startswith(f"The check {check.__name__} ")
    assert advice in text


async def test_an_answer_that_is_none_refuses_in_every_place() -> None:
    client = testing.FakeRESTClient()
    plain = shop().find(["buy"]).command
    of_the_bot = commands.CommandRegistry(client, checks=[forgets_await])
    of_a_plugin = commands.CommandRegistry(client)
    of_a_group = commands.CommandRegistry(client)
    of_the_bot.add(plain)
    of_a_plugin.add(plain, checks=[forgets_await])
    of_a_group.add(
        commands.Group("shop", "Shop", [plain], checks=[forgets_await])
    )

    for registry, path in (
        (of_the_bot, ["buy"]),
        (of_a_plugin, ["buy"]),
        (of_a_group, ["shop", "buy"]),
    ):
        person = testing.FakeContext()
        await registry.run(registry.find(path), person, {})
        assert [one.content for one in person.answers] == [REFUSED]
    pages = type(
        "Secrets",
        (components.Pages,),
        {
            "name": "secrets",
            "checks": (returns_a_check,),
            "count": None,
            "show": None,
        },
    )()
    with pytest.raises(errors.CheckFailedError, match=REFUSED):
        await pages.open(testing.FakeContext())


async def test_a_check_with_its_own_words_keeps_them() -> None:
    async def closed(context: interactions.Context) -> bool:
        raise errors.CheckFailedError("We are closed.")

    assert await use(closed, testing.FakeContext()) == "We are closed."


class Nobody:
    """A check made of an object."""

    async def __call__(self, context: interactions.Context) -> bool:
        return False


class Buy(commands.Command):
    """The command as a class, with a check of its own."""

    name = "buy"
    description = "Buy something"
    checks = (Nobody(),)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("Thanks")


async def test_false_refuses_in_every_place_for_commands() -> None:
    client = testing.FakeRESTClient()
    of_a_class = commands.CommandRegistry(client)
    of_a_class.add(Buy())
    of_the_bot = commands.CommandRegistry(client, checks=[Nobody()])
    of_a_plugin = commands.CommandRegistry(client)
    of_a_group = commands.CommandRegistry(client)
    plain = shop().find(["buy"]).command
    of_the_bot.add(plain)
    of_a_plugin.add(plain, checks=[Nobody()])
    of_a_group.add(commands.Group("shop", "Shop", [plain], checks=[Nobody()]))

    for registry, path in (
        (of_a_class, ["buy"]),
        (of_the_bot, ["buy"]),
        (of_a_plugin, ["buy"]),
        (of_a_group, ["shop", "buy"]),
    ):
        person = testing.FakeContext()
        await registry.run(registry.find(path), person, {})
        assert [one.content for one in person.answers] == [REFUSED]


async def test_false_refuses_in_a_test_and_in_chat() -> None:
    (answer,) = await testing.run(Buy())
    assert (answer.content, answer.is_private) == (REFUSED, True)
    assert await testing.say("!buy", Buy()) == [REFUSED]


async def test_whoever_is_refused_gets_no_suggestions(discord, rest) -> None:
    registry = commands.CommandRegistry(rest)

    @registry.command(
        checks=[Nobody()], options={"who": commands.string(autocomplete=True)}
    )
    async def greet(context: interactions.Context, who: str) -> None:
        """Greet somebody."""
        await context.respond(who)

    @greet.suggests
    async def names(option: str, text: str) -> list[str]:
        return ["Ada"]

    await rest.set_commands(9, registry.payload())
    ada = fake_discord.FakePerson(discord)
    raw = json.dumps(ada.type("greet", "who", "A")).encode()
    await registry.handle(events.decode("INTERACTION_CREATE", raw))

    assert ada.answer["type"] == 8
    assert not ada.answer.get("choices")


async def test_before_ready_nobody_knows_what_the_bot_may_do(
    discord, rest, caplog
) -> None:
    registry = shop(rest, checks=[hooks.BotNeeds(P.BAN_MEMBERS)])
    reader = chat.ChatReader(registry, rest, prefix="!")
    ada = fake_discord.FakePerson(discord, channel_id=HERE)
    raw = json.dumps(ada.write("!buy")).encode()

    await reader.handle(events.decode("MESSAGE_CREATE", raw))

    texts = [message["content"] for message in discord.channels[HERE]]
    assert texts == ["!buy", "Something went wrong."]
    assert "the event Ready" in caplog.text
