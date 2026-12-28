"""An answer in chat can change, and a private one is never public."""

import asyncio
from collections.abc import AsyncIterator
import json

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful

HERE = 5
"""The channel in which people write. Everybody can read it."""

CLOSED = "This answer is only for you, but I cannot send you a direct message."
Permissions = permissions.Permissions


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
def ada(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord, channel_id=HERE)


def write(rest, person, text: str = "!try") -> events.MessageCreate:
    raw = json.dumps(person.write(text)).encode()
    event = events.decode("MESSAGE_CREATE", raw, client=rest)
    assert isinstance(event, events.MessageCreate)
    return event


def ask(rest, person) -> chat.ChatContext:
    """Writes a message, and returns the context for its command."""
    return chat.ChatContext(write(rest, person), rest)


def answers(discord, channel: int = HERE) -> list[str]:
    """Returns what the bot wrote into a channel."""
    return [
        message["content"]
        for message in discord.channels[channel]
        if message["author"]["username"] == "phobos"
    ]


def direct(discord, person) -> list[str]:
    """Returns the direct messages from the bot to someone."""
    return answers(discord, discord.direct.get(person.id, -1))


# Each answer is its own message.


async def test_every_answer_reaches_only_its_own_message(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    one = await context.respond("One")
    two = await context.respond("Two")
    three = await context.respond("Three", private=True)
    await two.edit("Two!")
    await three.edit("Three!")
    await one.edit("One!")
    assert answers(discord) == ["One!", "Two!"]
    assert direct(discord, ada) == ["Three!"]

    await two.delete()
    await three.delete()
    await context.update("One!!")  # The others were not the first one.
    assert answers(discord) == ["One!!"]
    assert direct(discord, ada) == []


async def test_the_last_edit_wins_also_after_a_slow_one(
    discord, rest, ada
) -> None:
    answer = await ask(rest, ada).respond("One")

    discord.lag_next(0.05)
    await asyncio.gather(answer.edit("Two"), answer.edit("Three"))
    discord.lag_next(0.05)
    await asyncio.gather(answer.edit("Four"), answer.delete())

    assert answers(discord) == []
    methods = [call.method for call in discord.calls]
    assert methods == ["POST", "PATCH", "PATCH", "PATCH", "DELETE"]


async def test_an_answer_costs_no_call_and_has_the_right_limits(
    discord, rest, ada
) -> None:
    answer = await ask(rest, ada).respond("One")
    assert len(discord.calls) == 1

    for message, parts in (
        ("", {}),
        ("Yes", {"silent": True}),
        ("Yes", {"poll": layouts.Poll("Why?", ["So"])}),
    ):
        with pytest.raises(errors.InvalidMessageError):
            await answer.edit(message, **parts)
    assert len(discord.calls) == 1


async def test_an_edit_pings_nobody_but_the_person_who_asked(
    discord, rest, ada
) -> None:
    answer = await ask(rest, ada).respond("One")

    await answer.edit(f"@everyone @here <@&5> <@6> <@{ada.id}>")

    assert discord.pings == [f"users:{ada.id}"]


async def test_the_message_of_an_answer_is_asked_for_again(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)
    answer = await context.respond("One")
    secret = await context.respond("Secret", private=True)
    await context.update("One!")

    message = await answer.fetch_message()
    await message.react("\N{HOT BEVERAGE}")

    assert message.content == "One!"
    assert (await secret.fetch_message()).content == "Secret"
    assert discord.reactions == [(message.id, "\N{HOT BEVERAGE}")]


async def test_a_deleted_answer_is_an_error_and_never_another_one(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)
    answer = await context.respond("One")
    await answer.delete()
    await context.respond("Two")

    for work in (
        lambda: answer.edit("Three"),
        answer.delete,
        answer.fetch_message,
    ):
        with pytest.raises(errors.NotFoundError):
            await work()

    assert answers(discord) == ["Two"]


# `context.delete`.


async def test_delete_takes_back_the_first_answer(discord, rest, ada) -> None:
    context = ask(rest, ada)

    await context.respond("One")
    await context.respond("Two")
    await context.delete()
    assert answers(discord) == ["Two"]
    # Nobody has touched the message with the command.
    assert discord.channels[HERE][0]["content"] == "!try"

    await context.update("Three")
    await context.update("Four")
    assert answers(discord) == ["Two", "Four"]


async def test_without_an_answer_there_is_nothing_to_delete(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    with pytest.raises(errors.CommandError, match=r"context\.respond"):
        await context.delete()

    assert discord.calls == []


# A private answer that cannot arrive.


async def test_a_lost_answer_never_leads_to_the_public_notice(
    discord, rest, ada
) -> None:
    discord.closed.add(ada.id)
    context = ask(rest, ada)

    answer = await context.respond("Secret 1", private=True)
    await answer.edit("Secret 2")
    assert answers(discord) == [CLOSED, CLOSED]
    with pytest.raises(errors.CheckFailedError, match="only for you"):
        await answer.fetch_message()
    # There is nothing to delete, and that is not the fault of the code.
    await context.delete()
    other = await context.respond("Secret 3", private=True)
    await other.delete()

    assert answers(discord) == [CLOSED] * 3
    assert direct(discord, ada) == []
    methods = {call.method for call in discord.calls}
    assert methods == {"POST"}  # Nothing was changed or deleted.


async def test_a_lost_answer_can_still_arrive_later(
    discord, rest, ada
) -> None:
    discord.closed.add(ada.id)
    context = ask(rest, ada)
    answer = await context.respond("Secret 1", private=True)

    discord.closed.clear()  # The person has changed their settings.
    await answer.edit("Secret 2")
    await answer.edit("Secret 3")

    assert direct(discord, ada) == ["Secret 3"]
    assert answers(discord) == [CLOSED]


async def test_after_a_private_answer_an_update_stays_private(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    await context.respond("Secret 1", private=True)
    await context.delete()
    await context.respond("For all")
    await context.update("Secret 2")

    assert direct(discord, ada) == ["Secret 2"]
    assert answers(discord) == ["For all"]


# What the context knows.


async def test_the_context_has_the_message_and_asks_for_the_channel(
    discord, rest, ada
) -> None:
    discord.add_channel(HERE)
    context = ask(rest, ada)

    assert context.message is context.event
    assert context.locale is None
    assert discord.calls == []
    channel = await context.fetch_channel()
    await channel.send("For everybody")

    assert (channel.id, channel.guild_id) == (HERE, 20)
    assert answers(discord) == ["For everybody"]


async def run(rest, person, **settings) -> chat.ChatReader:
    """Lets someone use a command, exactly as in a bot."""

    async def work(context: interactions.Context) -> None:
        await context.respond("Done")

    registry = commands.CommandRegistry(rest)
    registry.add(commands.command("try", "Try it", **settings)(work))
    reader = chat.ChatReader(registry, rest, prefix="!")
    await reader.handle(ready())
    await reader.handle(write(rest, person))
    return reader


def ready() -> events.Ready:
    """Returns what tells the reader who the bot is."""
    raw = {
        "v": 10,
        "user": {"id": "1", "username": "phobos", "bot": True},
        "guilds": [],
        "session_id": "a",
        "resume_gateway_url": "wss://example",
        "application": {"id": "9"},
    }
    event = events.decode("READY", json.dumps(raw).encode())
    assert isinstance(event, events.Ready)
    return event


async def test_discord_says_what_the_bot_may_do(discord, rest, ada) -> None:
    needs = [hooks.BotNeeds(Permissions.BAN_MEMBERS)]

    discord.permissions[HERE, ada.id] = int(Permissions.BAN_MEMBERS)
    for flags in (
        Permissions.KICK_MEMBERS,
        Permissions.BAN_MEMBERS,
        Permissions.ADMINISTRATOR,
    ):
        discord.permissions[HERE, 1] = int(flags)
        await run(rest, ada, checks=needs)

    assert answers(discord) == [
        "I need these permissions: Ban Members.",
        "Done",
        "Done",
    ]


async def test_a_context_of_your_own_learns_who_the_bot_is(
    discord, rest, ada
) -> None:
    class Loud(chat.ChatContext):
        """Knows nothing about `bot_id`."""

    class Reader(chat.ChatReader):
        def build_context(self, event) -> interactions.Context:
            return Loud(event, rest)

    async def work(context: interactions.Context) -> None:
        mine = await context.fetch_own_permissions()
        await context.respond(", ".join(mine.titles()))

    registry = commands.CommandRegistry(rest)
    registry.add(commands.command("try", "Try it")(work))
    reader = Reader(registry, rest, prefix="!")
    discord.permissions[HERE, 1] = int(Permissions.BAN_MEMBERS)
    await reader.handle(ready())
    await reader.handle(write(rest, ada))

    assert answers(discord) == ["Ban Members"]


@pytest.mark.parametrize("knows_itself", [True, False])
async def test_when_nobody_can_say_what_the_bot_may_do_nothing_runs(
    discord, rest, ada, caplog, knows_itself
) -> None:
    context = ask(rest, ada)
    if knows_itself:  # But Discord does not answer.
        context.bot_id = models.Snowflake(1)
        discord.refuse_next(403, 50001, "Missing Access")
    log: list[str] = []

    async def work(context: interactions.Context) -> None:
        log.append("ran")

    registry = commands.CommandRegistry(rest)
    needs = [hooks.BotNeeds(Permissions.BAN_MEMBERS)]
    registry.add(commands.command("try", "Try it", checks=needs)(work))
    await registry.run(registry.find(["try"]), context, {})

    assert log == []
    (record,) = caplog.records
    if knows_itself:
        assert answers(discord)[0].startswith("I am not allowed to do this.")
    else:
        assert answers(discord) == ["Something went wrong."]
        assert "context.bot_id" in str(record.exc_info[1])


async def test_a_direct_message_has_the_rights_that_discord_names(
    discord, rest
) -> None:
    eve = fake_discord.FakePerson(discord, guild_id=None, channel_id=8)
    context = ask(rest, eve)

    mine = await context.fetch_own_permissions()

    # From the page "Receiving and Responding", under `app_permissions`.
    assert mine == (
        Permissions.ATTACH_FILES
        | Permissions.EMBED_LINKS
        | Permissions.MENTION_EVERYONE
        | Permissions.USE_EXTERNAL_EMOJIS
    )
    assert discord.calls == []
