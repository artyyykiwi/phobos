"""A chat command answers the right people, in the right place."""

import asyncio
from collections.abc import AsyncIterator, Callable
import json

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import layouts
from phobos import permissions
from phobos import restful
from phobos.chat import contexts

HERE = 5
"""The channel in which people write. Everybody can read it."""

CLOSED = "This answer is only for you, but I cannot send you a direct message."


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


@pytest.fixture
def quick(monkeypatch) -> None:
    """Makes Phobos show "typing" almost at once, and often."""
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)
    monkeypatch.setattr(contexts, "TYPING_PAUSE", 0.01)


def ask(rest, person, text: str = "!try") -> chat.ChatContext:
    """Writes a message, and returns the context for its command."""
    raw = json.dumps(person.write(text)).encode()
    event = events.decode("MESSAGE_CREATE", raw)
    assert isinstance(event, events.MessageCreate)
    return chat.ChatContext(event, rest)


async def run(rest, person, command: Callable, **settings) -> None:
    """Lets someone use a command, exactly as in a bot."""
    registry = commands.CommandRegistry(rest)
    registry.add(commands.command("try", "Try it", **settings)(command))
    context = ask(rest, person)
    await registry.run(registry.find(["try"]), context, {})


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


# Answers and pings.


async def test_every_answer_is_a_reply_to_the_message(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    await context.respond("One")
    await context.respond("Two")

    question, *replies = discord.channels[HERE]
    assert [reply["content"] for reply in replies] == ["One", "Two"]
    assert [reply["message_reference"] for reply in replies] == [
        {"message_id": question["id"]}
    ] * 2
    assert discord.pings == []


async def test_the_answer_comes_even_if_the_question_is_gone(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)
    discord.channels[HERE].clear()

    await context.respond("Still here")

    assert answers(discord) == ["Still here"]


@pytest.mark.parametrize("status", [400, 403])  # Discord does not say.
async def test_without_the_right_to_read_history_the_answer_still_comes(
    discord, rest, ada, status
) -> None:
    context = ask(rest, ada)

    discord.refuse_next(status, 160002, "Cannot reply")
    await context.respond("Banned")
    await context.update("Banned for a day")

    assert answers(discord) == ["Banned for a day"]
    answer = discord.channels[HERE][-1]
    assert "message_reference" not in answer


async def test_any_other_refusal_of_an_answer_is_an_error(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    discord.refuse_next(403, 50013, "Missing Permissions")
    with pytest.raises(errors.ForbiddenError):
        await context.respond("Banned")

    assert len(discord.calls) == 1


async def test_an_answer_pings_nobody_but_the_person_who_asked(
    discord, rest, ada
) -> None:
    text = f"@everyone @here <@&5> <@6> <@{ada.id}>"
    context = ask(rest, ada, f"!say {text}")

    await context.respond(text)
    await context.update(text)
    await context.respond(layouts.layout(layouts.text(text)))
    await context.respond(text, private=True)

    assert discord.pings == [f"users:{ada.id}"] * 4


async def test_a_command_can_name_the_people_to_ping(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)
    text = f"@everyone <@&5> <@6> <@7> <@{ada.id}>"

    for mentions in (
        layouts.Mentions(users=[6]),
        layouts.Mentions(users=False),
        layouts.Mentions(users=False, roles=[5], everyone=True),
    ):
        await context.respond(layouts.Message(content=text, mentions=mentions))

    assert discord.pings == ["users:6", "roles:5", "everyone"]


async def test_update_changes_the_first_answer_or_gives_it(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    await context.update("Working")
    await context.respond("Beside it")
    await context.update("Finished")

    assert answers(discord) == ["Finished", "Beside it"]


async def test_answers_at_the_same_moment_keep_their_order(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)
    discord.lag_next(0.05)

    await asyncio.gather(
        context.respond("One"), context.respond("Two"), context.update("1")
    )

    assert answers(discord) == ["1", "Two"]


async def test_a_message_that_is_too_large_sends_nothing(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    with pytest.raises(errors.InvalidMessageError):
        await context.respond("x" * 2001)

    assert discord.calls == []


# Private answers.


async def test_a_private_answer_goes_to_the_person_and_not_the_channel(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    await context.respond("Your balance: 5", private=True)
    await context.update("Your balance: 6")
    await context.respond("Done")

    assert direct(discord, ada) == ["Your balance: 6"]
    assert answers(discord) == ["Done"]


async def test_an_ephemeral_command_answers_only_the_person(
    discord, rest, ada
) -> None:
    async def balance(context) -> None:
        await context.update("Wait")
        await context.update("Your balance: 5")
        raise errors.CheckFailedError("Your account is closed.")

    await run(rest, ada, balance, ephemeral=True)

    assert direct(discord, ada) == [
        "Your balance: 5",
        "Your account is closed.",
    ]
    assert answers(discord) == []


async def test_in_a_direct_message_the_private_answer_is_a_reply(
    discord, rest
) -> None:
    eve = fake_discord.FakePerson(discord, guild_id=None, channel_id=8)
    context = ask(rest, eve)

    await context.respond("Your balance: 5", private=True)

    assert answers(discord, 8) == ["Your balance: 5"]
    assert "message_reference" in discord.channels[8][1]
    assert len(discord.calls) == 1


async def test_a_private_answer_that_cannot_arrive_is_never_public(
    discord, rest, ada
) -> None:
    discord.closed.add(ada.id)
    context = ask(rest, ada)

    await context.respond("Your balance: 5", private=True)
    await context.update("Your balance: 6")
    assert answers(discord) == [CLOSED, CLOSED]

    # It stays private even if there is a public answer in between.
    await context.respond("Done")
    await context.update("Your balance: 7")
    assert answers(discord) == [CLOSED, CLOSED, "Done", CLOSED]
    assert direct(discord, ada) == []


async def test_after_any_error_a_private_answer_stays_private(
    discord, rest, ada
) -> None:
    context = ask(rest, ada)

    discord.refuse_next(400, 40003, "Too fast")
    with pytest.raises(errors.HTTPError):
        await context.respond("Your balance: 5", private=True)
    await context.respond("Done")
    await context.update("Your balance: 6")
    await context.update("Your balance: 7")

    assert answers(discord) == ["Done"]
    assert direct(discord, ada) == ["Your balance: 7"]


async def test_the_log_says_why_direct_messages_do_not_work_at_all(
    discord, rest, ada, caplog
) -> None:
    context = ask(rest, ada)

    discord.refuse_next(403, 20026, "This bot has been flagged")
    await context.respond("Your balance: 5", private=True)

    assert answers(discord) == [CLOSED]
    (record,) = caplog.records
    assert "This bot has been flagged" in record.getMessage()
    assert "balance" not in caplog.text


async def test_a_private_error_that_cannot_arrive_is_no_silence(
    discord, rest, ada, caplog
) -> None:
    async def fail(context) -> None:
        raise errors.CheckFailedError("Your account is closed.")

    discord.closed.add(ada.id)
    await run(rest, ada, fail, ephemeral=True)

    assert answers(discord) == [CLOSED]
    assert caplog.records == []


async def test_a_public_answer_can_change_after_a_private_one_was_lost(
    discord, rest, ada
) -> None:
    discord.closed.add(ada.id)
    context = ask(rest, ada)

    await context.respond("Working")
    await context.respond("Your balance: 5", private=True)
    await context.update("Finished")

    assert answers(discord) == ["Finished", CLOSED]


# Refusals and errors.


async def test_a_refusal_and_an_error_are_replies_in_the_channel(
    discord, rest, ada
) -> None:
    async def refuse(context) -> None:
        raise errors.CheckFailedError("The shop opens at 8.")

    async def fail(context) -> None:
        raise LookupError("the password is 1234")

    await run(rest, ada, refuse)
    await run(rest, ada, fail)

    assert answers(discord) == [
        "The shop opens at 8.",
        "Something went wrong.",
    ]
    assert discord.direct == {}


# Showing "typing".


async def test_a_slow_command_shows_typing_until_its_answer(
    discord, rest, ada, monkeypatch
) -> None:
    monkeypatch.setattr(contexts, "TYPING_PAUSE", 0.01)
    before: list[int] = []
    context = ask(rest, ada)
    loop = asyncio.get_running_loop()
    start = loop.time()

    async with context.watch():
        await fake_discord.until(lambda: discord.typing)
        waited = loop.time() - start
        await fake_discord.until(lambda: len(discord.typing) > 3)
        await context.respond("Finished")
        before = [*discord.typing]
        await asyncio.sleep(0.05)  # Longer than the pause.

    assert contexts.PATIENCE == 2.0
    assert 1.95 < waited < 3
    assert set(before) == {HERE}
    assert discord.typing == before
    assert answers(discord) == ["Finished"]


async def test_typing_is_shown_again_before_it_runs_out() -> None:
    # "Which expires after 10 seconds."
    assert 5 <= contexts.TYPING_PAUSE < 10


async def test_a_quick_answer_never_shows_typing(
    discord, rest, ada, quick
) -> None:
    async def answer(context) -> None:
        await context.respond("Six")
        await asyncio.sleep(0.05)  # Longer than the patience.

    await run(rest, ada, answer)

    assert discord.typing == []


async def test_typing_does_not_come_back_after_an_update(
    discord, rest, ada, quick
) -> None:
    before: list[int] = []

    async def slow(context) -> None:
        await fake_discord.until(lambda: discord.typing)
        await context.update("Working")
        before.extend(discord.typing)
        await asyncio.sleep(0.05)  # Longer than the pause.

    await run(rest, ada, slow)

    assert discord.typing == before


async def test_typing_that_fails_in_any_way_does_not_matter(
    ada, quick, caplog
) -> None:
    class Broken:
        async def show_typing(self, channel_id: int) -> None:
            raise LookupError("no such call")

    async with ask(Broken(), ada).watch():
        await fake_discord.until(lambda: caplog.records)

    assert "no such call" in caplog.text


async def test_typing_that_discord_refuses_does_not_matter(
    discord, rest, ada, quick, caplog
) -> None:
    async def slow(context) -> None:
        await fake_discord.until(lambda: caplog.records)
        await context.respond("Six")

    discord.refuse_next(403, 50013, "Missing Permissions")
    await run(rest, ada, slow)

    assert answers(discord) == ["Six"]
    (record,) = caplog.records
    assert "could not show that it types" in record.getMessage()
    assert "Missing Permissions" in record.getMessage()


async def test_a_cancelled_command_leaves_no_task(
    discord, rest, ada, quick
) -> None:
    async def forever(context) -> None:
        await asyncio.sleep(60)

    discord.lag_next(1.0)  # So "typing" is still on its way.
    task = asyncio.create_task(run(rest, ada, forever))
    await fake_discord.until(lambda: discord.calls)
    task.cancel()
    await asyncio.wait([task])

    assert task.cancelled()
    # The connections of the fake server come and go by themselves.
    left = [
        repr(one) for one in asyncio.all_tasks() if "phobos/chat/" in repr(one)
    ]
    assert left == []


async def test_a_command_ends_after_its_last_call(ada, quick) -> None:
    log: list[str] = []

    class Slow:
        async def show_typing(self, channel_id: int) -> None:
            log.append("call")
            try:
                await asyncio.sleep(60)
            finally:
                await asyncio.sleep(0.01)  # Closing takes a moment.
                log.append("closed")

    async with ask(Slow(), ada).watch():
        await fake_discord.until(lambda: log)

    assert log == ["call", "closed"]


# Permissions.


async def allowed(context) -> None:
    await context.respond("Done")


async def test_permissions_come_from_discord(discord, rest, ada) -> None:
    needs = [hooks.Needs(permissions.Permissions.BAN_MEMBERS)]
    for flags in (
        permissions.Permissions.KICK_MEMBERS,
        permissions.Permissions.BAN_MEMBERS,
        permissions.Permissions.ADMINISTRATOR,
    ):
        discord.permissions[HERE, ada.id] = int(flags)
        await run(rest, ada, allowed, checks=needs)

    assert answers(discord) == [
        "You need these permissions: Ban Members.",
        "Done",
        "Done",
    ]
    path = f"/channels/{HERE}/permissions/member/{ada.id}"
    assert discord.calls[0].path == path


async def test_without_an_answer_about_permissions_nobody_may(
    discord, rest, ada, caplog
) -> None:
    needs = [hooks.Needs(permissions.Permissions.BAN_MEMBERS)]

    await run(rest, ada, allowed, checks=needs)

    assert answers(discord) == ["Something went wrong."]
    assert caplog.records[0].exc_info[0] is errors.NotFoundError


async def test_nobody_has_permissions_in_a_direct_message(
    discord, rest
) -> None:
    eve = fake_discord.FakePerson(discord, guild_id=None, channel_id=8)
    context = ask(rest, eve)

    assert context.guild_id is None
    assert await context.fetch_permissions() == permissions.Permissions(0)
    assert discord.calls == []
