"""People get an answer in time, and only they see what is private."""

import asyncio
from collections.abc import AsyncIterator
import gc
import json
import logging
import time
from typing import override

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful
from phobos.interactions import contexts
from phobos.restful import transport

ROLL = {"type": 1, "name": "roll", "description": "Roll a die"}
THINKING = 1 << 7
PRIVATE = 1 << 6


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        server.commands = [ROLL]
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
def ada(discord) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(discord)


@pytest.fixture
def quick(monkeypatch) -> None:
    """Makes Phobos ask for more time almost at once."""
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)


@pytest.fixture
def hasty(monkeypatch) -> None:
    """Makes the client try again almost at once, but still four times."""
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.01, 0.01))


def read(raw: dict) -> events.InteractionCreate:
    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    assert isinstance(event, events.InteractionCreate)
    return event


def message(discord, text: str = "Old", flags: int = 0) -> dict:
    """Returns a message with a button that people can click."""
    discord.fill(5, 1)
    return discord.channels[5][-1] | {"content": text, "flags": flags}


def shown(discord) -> list[tuple[str, bool]]:
    """Returns every later message, and whether it is private."""
    return [
        (one["content"], bool(one["flags"] & PRIVATE))
        for one in discord.channels[0]
    ]


class Quiet:
    """The calls that answer, but nothing goes over a connection."""

    async def create_answer(self, *args, **more) -> None: ...

    async def edit_answer(self, *args, **more) -> None: ...

    async def delete_answer(self, *args, **more) -> None: ...

    async def send_follow_up(self, *args, **more) -> None: ...


async def nothing() -> None:
    """Does its work, but never answers."""


async def cancelled_task() -> None:
    """Waits for a task that somebody else cancelled."""
    other = asyncio.create_task(asyncio.sleep(60))
    other.cancel()
    await other


async def thinking(discord, person) -> None:
    """Waits until the person sees that the bot is thinking."""
    await fake_discord.until(
        lambda: person.tokens[-1] in discord.answers, seconds=5
    )


# What comes first, and what comes later.


async def test_the_first_answer_and_the_next_ones(discord, rest, ada) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    await context.respond("One")
    await context.respond("Two")
    await context.respond("Three", private=True)

    assert ada.answer["type"] == 4
    assert ada.answer["message"]["content"] == "One"
    assert shown(discord) == [("Two", False), ("Three", True)]
    assert context.is_answered


async def test_a_private_context_answers_in_private(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    context.is_private = True

    await context.respond("One")
    await context.respond("Two")
    await context.respond("Three", private=False)

    assert ada.answer["message"]["flags"] == PRIVATE
    assert shown(discord) == [("Two", True), ("Three", False)]
    assert discord.public == ["Three"]


async def test_buttons_go_with_text_and_with_a_message(rest, ada) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    row = layouts.row(models.Button(label="Again", custom_id="again"))
    other = layouts.row(models.Button(label="Stop", custom_id="stop"))

    await context.respond("Ready?", components=[row])
    answer = ada.answer["message"]
    assert answer["components"][0]["components"][0]["label"] == "Again"

    whole = layouts.Message(content="Now?", components=[row])
    await context.update(whole, components=[other])
    assert ada.answer["message"]["content"] == "Now?"
    assert len(ada.answer["message"]["components"]) == 2


async def test_a_silent_answer_after_thinking_still_arrives(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async with context.watch():
        await thinking(discord, ada)
        # Nobody chose to be slow, so this must not be an error.
        await context.respond("Six", silent=True)
        await context.respond("Seven", silent=True)

    assert ada.answer["message"]["content"] == "Six"
    assert ada.answer["message"]["flags"] == 0
    (later,) = discord.channels[0]
    assert later["flags"] == 1 << 12


async def test_a_change_is_never_silent_not_even_the_first_one(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    # It would work right now, but not a moment later.
    for given in ("Six", layouts.Message("Six", silent=True)):
        parts = {"silent": True} if isinstance(given, str) else {}
        with pytest.raises(errors.InvalidMessageError, match="silent: only"):
            await context.update(given, **parts)
    assert not context.is_answered
    assert discord.calls == []

    async with context.watch():
        await thinking(discord, ada)
        poll = layouts.Poll("Again?", ["Yes", "No"])
        await context.update("Six", poll=poll)
    assert ada.answer["message"]["poll"]["question"] == {"text": "Again?"}


async def test_update_in_a_command_changes_the_first_answer(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    await context.update("Working")
    await context.update("Finished")

    assert ada.answer["message"]["content"] == "Finished"
    assert discord.channels[0] == []


# Two seconds, and what happens around them.


async def test_a_slow_answer_replaces_thinking_after_two_seconds(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    start = time.monotonic()

    async with context.watch():
        await thinking(discord, ada)
        waited = time.monotonic() - start
        assert ada.answer["type"] == 5
        assert ada.answer["message"]["flags"] == THINKING
        await context.respond("Six")

    assert contexts.PATIENCE == 2.0
    assert 1.95 < waited < 3  # Then Discord gives up.
    assert ada.answer["message"]["content"] == "Six"
    assert ada.answer["message"]["flags"] == 0
    assert discord.channels[0] == []


@pytest.mark.parametrize("seconds", [1.98, 1.995, 2.0, 2.005, 2.02])
async def test_an_answer_at_the_moment_of_thinking_arrives_once(
    discord, rest, ada, seconds
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async with context.watch():
        await asyncio.sleep(seconds)
        await context.respond("Six")

    assert ada.answer["message"]["content"] == "Six"
    assert ada.answer["message"]["flags"] == 0
    assert discord.channels[0] == []


async def test_a_quick_answer_is_never_followed_by_thinking(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async with context.watch():
        await context.respond("Six")
        await asyncio.sleep(0.05)  # Longer than the patience.

    assert len(discord.calls) == 1


@pytest.mark.parametrize("steps", range(6))
async def test_work_can_end_at_the_very_moment_of_thinking(
    ada, monkeypatch, recwarn, steps
) -> None:
    monkeypatch.setattr(contexts, "PATIENCE", 0)
    context = interactions.InteractionContext(read(ada.use("roll")), Quiet())

    async with context.watch():
        await context.respond("Six")
        for _ in range(steps):  # In one of them, the task is brand new.
            await asyncio.sleep(0)
    del context
    gc.collect()

    # Python warns about a coroutine that nobody ever started.
    assert [str(one.message) for one in recwarn] == []


async def test_two_answers_at_once_both_arrive(discord, rest, ada) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    await asyncio.gather(context.respond("One"), context.respond("Two"))

    assert ada.answer["message"]["content"] == "One"
    assert shown(discord) == [("Two", False)]


async def test_thinking_waits_for_an_answer_that_is_on_its_way(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.lag_next(0.2)  # So "thinking" wants to start in the middle.

    async with context.watch():
        await context.respond("Six")

    assert [call.json["type"] for call in discord.calls] == [4]
    assert ada.answer["message"]["content"] == "Six"


@pytest.mark.parametrize("private", [True, False])
async def test_an_answer_during_the_call_for_thinking_waits_for_it(
    discord, rest, ada, quick, private
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.lag_next(0.1)
    discord.lag_next(0.1)

    async with context.watch():
        await fake_discord.until(lambda: discord.calls)
        assert not discord.answers  # "Thinking" is still on its way.
        await asyncio.gather(
            context.respond("One", private=private),
            context.respond("Two", private=private),
        )

    if private:
        assert ada.answer["message"] is None
        assert shown(discord) == [("One", True), ("Two", True)]
        assert discord.public == [""]
    else:
        assert ada.answer["message"]["content"] == "One"
        assert shown(discord) == [("Two", False)]


async def test_thinking_whose_reply_is_lost_still_gets_replaced(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.drop_next(after=True)  # Discord has it, and the bot asks again.

    async with context.watch():
        await thinking(discord, ada)
        await context.respond("My secret", private=True)

    assert shown(discord) == [("My secret", True)]
    assert "My secret" not in discord.public


# Nobody else reads what is private.


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("wanted", [True, False])
async def test_an_answer_after_thinking_is_as_private_as_it_wants(
    discord, rest, ada, before, wanted
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    context.is_private = before

    async with context.watch():
        await thinking(discord, ada)
        await context.respond("My secret", private=wanted)
        await context.respond("The end", private=wanted)

    if before is wanted:
        assert bool(ada.answer["message"]["flags"] & PRIVATE) is wanted
        assert ada.answer["message"]["content"] == "My secret"
        assert shown(discord) == [("The end", wanted)]
    else:
        # Nobody can change who sees "thinking", so it goes away.
        assert ada.answer["message"] is None
        assert shown(discord) == [("My secret", wanted), ("The end", wanted)]
    assert ("My secret" in discord.public) is not wanted


@pytest.mark.parametrize("before", [True, False])
async def test_update_after_thinking_is_as_private_as_the_context(
    discord, rest, ada, quick, before
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    context.is_private = before

    async with context.watch():
        await thinking(discord, ada)
        context.is_private = not before
        await context.update("Mine")
        await context.update("Mine too")

    assert shown(discord) == [("Mine too", not before)]
    assert ("Mine" in discord.public) is before
    assert ("Mine too" in discord.public) is before


@pytest.mark.usefixtures("quick", "hasty")
@pytest.mark.parametrize("private", [True, False])
@pytest.mark.parametrize("accident", ["drop_next", "fail_next"])
async def test_thinking_may_have_arrived_although_every_reply_was_lost(
    discord, rest, caplog, private, accident
) -> None:
    ada = fake_discord.FakePerson(discord)
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    go_wrong = getattr(discord, accident)
    go_wrong(after=True)
    for _ in range(3):
        go_wrong()

    async with context.watch():
        await fake_discord.until(lambda: caplog.records)
        await context.respond("One", private=private)
        await context.respond("Two", private=private)

    if private:
        assert shown(discord) == [("One", True), ("Two", True)]
        assert discord.public == [""]
    else:
        assert ada.answer["message"]["content"] == "One"
        assert shown(discord) == [("Two", False)]


async def test_update_finds_the_first_answer_after_thinking_went_away(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async with context.watch():
        await thinking(discord, ada)
        await context.respond("One", private=True)
        await context.respond("Two")
        await context.update("Three")

    assert shown(discord) == [("Three", True), ("Two", False)]
    assert discord.public == ["", "Two"]


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize(
    ("status", "code", "kind"),
    [
        (403, 50001, errors.ForbiddenError),
        # Discord may say so although everybody still sees "thinking".
        (404, 10008, errors.NotFoundError),
    ],
)
async def test_a_private_text_stays_here_if_thinking_cannot_go_away(
    discord, rest, status, code, kind
) -> None:
    ada = fake_discord.FakePerson(discord)
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async with context.watch():
        await thinking(discord, ada)
        discord.refuse_next(status, code, "No")
        with pytest.raises(kind):
            await context.respond("My secret", private=True)
        await context.respond("For all")

    assert discord.public == ["", "For all"]
    assert shown(discord) == []


# Buttons and forms on a message.


async def test_a_click_can_change_its_message_and_answer(
    discord, rest, ada
) -> None:
    event = read(ada.click("yes", message(discord)))
    context = interactions.InteractionContext(event, rest)

    await context.update("New")
    await context.respond("Only for you", private=True)
    await context.update("Newer")

    assert ada.answer["type"] == 7
    assert ada.answer["message"]["content"] == "Newer"
    assert shown(discord) == [("Only for you", True)]


async def test_a_click_can_answer_first_and_change_its_message_later(
    discord, rest, ada
) -> None:
    event = read(ada.click("yes", message(discord)))
    context = interactions.InteractionContext(event, rest)

    await context.respond("Only for you", private=True)
    await context.update("New")

    assert ada.answer["message"]["content"] == "New"
    assert shown(discord) == [("Only for you", True)]
    assert "Only for you" not in discord.public


async def test_a_slow_click_shows_nothing_and_can_still_do_both(
    discord, rest, ada, quick
) -> None:
    event = read(ada.click("yes", message(discord)))
    context = interactions.InteractionContext(event, rest)

    async with context.watch():
        await thinking(discord, ada)
        assert ada.answer["type"] == 6
        await context.respond("Only for you", private=True)
        await context.update("New")

    assert ada.answer["message"]["content"] == "New"
    assert shown(discord) == [("Only for you", True)]


async def test_a_click_without_an_answer_is_fine(
    discord, rest, ada, caplog
) -> None:
    event = read(ada.click("yes", message(discord)))
    context = interactions.InteractionContext(event, rest)

    await interactions.Supervisor().run(nothing, context, name="yes")

    assert ada.answer["type"] == 6
    assert caplog.records == []


# When something is missing or fails.


async def test_a_command_without_an_answer_says_done_and_warns(
    discord, rest, ada, caplog
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    await interactions.Supervisor().run(nothing, context, name="/roll")

    assert ada.answer["message"]["content"] == "Done."
    assert "/roll ended without an answer" in caplog.text
    assert ada.tokens[-1] not in caplog.text


async def test_a_form_without_an_answer_is_named_in_the_log(
    discord, rest, ada, caplog
) -> None:
    raw = ada.click("reason", message(discord)) | {"type": 5}
    discord.interactions.clear()  # A slash command opened this form.
    del raw["message"]
    context = interactions.InteractionContext(read(raw), rest)

    await interactions.Supervisor().run(nothing, context, name="the form")

    assert ada.answer["message"]["content"] == "Done."
    assert "the form ended without an answer" in caplog.text


async def test_a_slow_command_without_an_answer_ends_thinking(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    await interactions.Supervisor().run(
        lambda: thinking(discord, ada), context, name="/roll"
    )

    assert ada.answer["message"]["content"] == "Done."
    assert ada.answer["message"]["flags"] == 0


async def test_an_answer_that_discord_refuses_can_be_replaced(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    with pytest.raises(errors.InvalidMessageError):
        await context.respond("x" * 2001)
    assert not context.is_answered
    discord.refuse_next(400, 50035, "Invalid Form Body")
    with pytest.raises(errors.HTTPError):
        await context.respond("Bad")
    await context.respond("Good")

    assert ada.answer["message"]["content"] == "Good"
    assert context.is_answered


async def test_thinking_that_discord_refuses_does_not_stop_the_answer(
    discord, rest, ada, quick, caplog
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.refuse_next(400, 50035, "Invalid Form Body")

    async with context.watch():
        await fake_discord.until(lambda: caplog.records)
        await context.respond("Six")

    assert ada.answer["type"] == 4
    assert ada.answer["message"]["content"] == "Six"
    assert ada.tokens[-1] not in caplog.text


async def test_a_cancelled_first_answer_is_not_sent_twice(
    discord, rest, ada
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.lag_next(0.5, after=True)

    task = asyncio.create_task(context.respond("One"))
    await thinking(discord, ada)  # Discord has it, but the bot not yet.
    task.cancel()
    await asyncio.wait([task])
    await context.respond("Two", private=True)

    assert task.cancelled()
    assert ada.answer["message"]["content"] == "One"
    assert shown(discord) == [("Two", True)]


@pytest.mark.parametrize("seconds", [60, 0.05])
async def test_a_cancelled_command_leaves_no_task(
    discord, rest, ada, quick, seconds
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    ended = asyncio.Event()
    discord.lag_next(1.0)  # So "thinking" is still on its way.

    async def work() -> None:
        await asyncio.sleep(seconds)
        ended.set()

    task = asyncio.create_task(
        interactions.Supervisor().run(work, context, name="/roll")
    )
    await fake_discord.until(lambda: discord.calls)
    if seconds < 1:  # The command is done, and waits for "thinking".
        await fake_discord.until(ended.is_set)
    task.cancel()
    await asyncio.wait([task])

    assert task.cancelled()
    assert discord.answers == {}  # Nobody waited until it had arrived.
    # The connections of the fake server come and go by themselves.
    left = [
        repr(one)
        for one in asyncio.all_tasks()
        if "phobos/interactions" in repr(one)
    ]
    assert left == []


async def test_a_cancelled_command_waits_for_the_end_of_its_calls(
    ada, quick
) -> None:
    log: list[str] = []

    class Slow(Quiet):
        async def create_answer(self, *args, **more) -> None:
            log.append("call")
            try:
                await asyncio.sleep(60)
            finally:
                await asyncio.sleep(0.01)  # Closing takes a moment.
                log.append("closed")

    context = interactions.InteractionContext(read(ada.use("roll")), Slow())
    task = asyncio.create_task(
        interactions.Supervisor().run(
            lambda: asyncio.sleep(60), context, name="/roll"
        )
    )
    await fake_discord.until(lambda: log)
    task.cancel()
    await asyncio.wait([task])

    assert log == ["call", "closed"]


async def test_a_command_that_is_cancelled_early_never_shows_thinking(
    discord, rest, ada, quick
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    started = asyncio.Event()

    async def work() -> None:
        started.set()
        await asyncio.sleep(60)

    task = asyncio.create_task(
        interactions.Supervisor().run(work, context, name="/roll")
    )
    await started.wait()
    task.cancel()
    await asyncio.wait([task])
    await asyncio.sleep(0.05)  # Longer than the patience.

    assert discord.calls == []


# Who asked, and where.


async def test_the_context_knows_the_person_and_the_place(
    discord, rest
) -> None:
    eve = fake_discord.FakePerson(discord, name="eve", permissions=1 << 2)
    context = interactions.InteractionContext(read(eve.use("roll")), rest)

    assert context.user.username == "eve"
    assert context.member is context.event.member is not None
    assert context.guild_id == 20
    assert context.channel_id == 5
    allowed = await context.fetch_permissions()
    assert allowed == permissions.Permissions.BAN_MEMBERS


async def test_a_direct_message_has_no_server_and_no_permissions(
    discord, rest
) -> None:
    eve = fake_discord.FakePerson(discord, name="eve", guild_id=None)
    context = interactions.InteractionContext(read(eve.use("roll")), rest)

    assert context.user.username == "eve"
    assert context.member is None
    assert context.guild_id is None
    with pytest.raises(errors.CheckFailedError, match="works in a server"):
        await context.fetch_guild()
    assert not await context.fetch_permissions()


class ListContext(interactions.Context):
    """A second kind of context. It keeps the answers in a list."""

    def __init__(self) -> None:
        super().__init__(user=models.User(id=models.Snowflake(7)))
        self.sent: list[tuple[str, bool]] = []

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self.sent.append((message.content, private))

    @override
    async def change(self, message: layouts.Message) -> None:
        self.sent[-1] = (message.content, self.sent[-1][1])

    @override
    async def fetch_permissions(self) -> permissions.Permissions:
        return permissions.Permissions.BAN_MEMBERS


async def test_a_new_kind_of_context_needs_only_three_methods() -> None:
    context = ListContext()

    async def work() -> None:
        await context.respond("One")
        await context.update("Two")
        raise errors.CheckFailedError("Not you.")

    await interactions.Supervisor().run(work, context, name="work")

    assert context.is_answered
    assert context.sent == [("Two", False), ("Not you.", True)]


async def test_a_context_can_explain_a_problem_in_its_own_way() -> None:
    class Loud(ListContext):
        @override
        async def explain(self, text: str) -> None:
            await self.respond(text.upper())

    async def work() -> None:
        raise errors.CheckFailedError("Not you.")

    context = Loud()
    await interactions.Supervisor().run(work, context, name="work")

    assert context.sent == [("NOT YOU.", False)]


# Who hears about an error.


async def fail() -> None:
    raise LookupError("the password is 1234")


async def test_an_error_is_hidden_from_the_person_and_logged(caplog) -> None:
    context = ListContext()

    await interactions.Supervisor().run(fail, context, name="/work")

    assert context.sent == [("Something went wrong.", True)]
    (record,) = caplog.records
    assert record.getMessage() == "/work failed"
    assert record.exc_info is not None
    assert record.exc_info[0] is LookupError


async def test_the_nearest_handler_gets_the_error(caplog) -> None:
    supervisor = interactions.Supervisor()
    context = ListContext()
    got = []

    async def near(context, error: Exception) -> None:
        got.append(("near", error))
        if "password" in str(error):
            raise error

    async def far(context, error: Exception) -> None:
        got.append(("far", error))

    supervisor.error_handler = far
    await supervisor.run(fail, context, name="/work", on_error=near)

    assert [who for who, _ in got] == ["near", "far"]
    assert got[0][1] is got[1][1]
    # Nobody answered, so the person would wait for nothing.
    assert context.sent == [("Something went wrong.", True)]
    assert caplog.records == []


async def test_no_handler_gets_a_refusal(caplog) -> None:
    supervisor = interactions.Supervisor()
    context = ListContext()

    async def refuse() -> None:
        raise errors.CheckFailedError("Not you.")

    async def handler(context, error: Exception) -> None:
        raise AssertionError

    supervisor.error_handler = handler
    await supervisor.run(refuse, context, name="/work", on_error=handler)

    assert context.sent == [("Not you.", True)]
    assert caplog.records == []


async def test_a_handler_that_answers_has_the_last_word(caplog) -> None:
    context = ListContext()

    async def near(context, error: Exception) -> None:
        await context.respond("Try a smaller number.")

    await interactions.Supervisor().run(
        fail, context, name="/work", on_error=near
    )

    assert context.sent == [("Try a smaller number.", False)]
    assert caplog.records == []


async def test_a_handler_that_fails_too_is_logged_beside_the_first_error(
    caplog,
) -> None:
    supervisor = interactions.Supervisor()
    context = ListContext()

    async def broken(context, error: Exception) -> None:
        raise ZeroDivisionError

    supervisor.error_handler = broken
    await supervisor.run(fail, context, name="/work")

    assert context.sent == [("Something went wrong.", True)]
    kinds = [record.exc_info[0] for record in caplog.records]
    assert kinds == [LookupError, ZeroDivisionError]


async def test_a_handler_can_refuse_with_a_text(caplog) -> None:
    context = ListContext()

    async def near(context, error: Exception) -> None:
        raise errors.CheckFailedError("The shop opens at 8.")

    await interactions.Supervisor().run(
        fail, context, name="/work", on_error=near
    )

    assert context.sent == [("The shop opens at 8.", True)]
    assert caplog.records == []


async def test_a_task_that_somebody_else_cancelled_is_a_failure(
    caplog,
) -> None:
    context = ListContext()

    await interactions.Supervisor().run(cancelled_task, context, name="/work")

    assert context.sent == [("Something went wrong.", True)]
    assert "/work failed" in caplog.text


@pytest.mark.usefixtures("quick")
async def test_a_handler_that_waits_for_a_cancelled_task_fails_too(
    discord, rest, ada, caplog
) -> None:
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async def work() -> None:
        await thinking(discord, ada)
        raise LookupError

    async def near(context, error: Exception) -> None:
        await cancelled_task()

    await interactions.Supervisor().run(
        work, context, name="/roll", on_error=near
    )

    assert shown(discord) == [("Something went wrong.", True)]
    assert discord.public == [""]
    first, second = caplog.records
    assert first.getMessage() == "/roll failed"
    assert first.exc_info[0] is LookupError
    assert second.getMessage() == "A handler for the errors of /roll failed"
    assert "in cancelled_task" in caplog.text  # So people can find it.


async def test_a_real_cancel_gets_out(caplog) -> None:
    context = ListContext()
    task = asyncio.create_task(
        interactions.Supervisor().run(
            lambda: asyncio.sleep(60), context, name="/work"
        )
    )
    await asyncio.sleep(0)
    task.cancel()
    await asyncio.wait([task])

    assert task.cancelled()
    assert context.sent == []


@pytest.mark.parametrize("text", ["x" * 2001, "", " "])
@pytest.mark.parametrize("is_slow", [True, False])
@pytest.mark.usefixtures("quick")
async def test_a_refusal_that_cannot_be_sent_is_still_no_success(
    discord, rest, caplog, text, is_slow
) -> None:
    ada = fake_discord.FakePerson(discord)
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async def refuse() -> None:
        if is_slow:
            await thinking(discord, ada)
        raise errors.CheckFailedError(text)

    await interactions.Supervisor().run(refuse, context, name="/ban")

    if is_slow:
        assert shown(discord) == [("Something went wrong.", True)]
        assert discord.public == [""]  # That was "thinking".
    else:
        assert ada.answer["message"]["content"] == "Something went wrong."
        assert discord.public == []
    assert "Discord would refuse this message" in caplog.text


@pytest.mark.usefixtures("quick", "hasty")
@pytest.mark.parametrize("statuses", [[404], [503, 503, 503, 503]])
async def test_a_failed_command_is_never_done_if_nobody_can_be_told(
    discord, rest, caplog, statuses
) -> None:
    ada = fake_discord.FakePerson(discord)
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    async def pay() -> None:
        await thinking(discord, ada)
        for status in statuses:  # Now "thinking" cannot go away.
            discord.fail_next(status)
        raise LookupError

    await interactions.Supervisor().run(pay, context, name="/pay")

    assert discord.public == [""]  # Everybody still sees "thinking".
    assert shown(discord) == []
    assert "/pay failed" in caplog.text
    assert "ended without an answer" not in caplog.text


async def test_any_error_of_the_calls_stays_inside(ada, quick, caplog) -> None:
    class Broken(Quiet):
        """Another object with the calls, and it has its own errors."""

        async def create_answer(self, *args, **more) -> None:
            raise ConnectionError

    supervisor = interactions.Supervisor()
    for work in (
        fail,
        nothing,
        lambda: fake_discord.until(lambda: caplog.records),  # "Thinking".
    ):
        caplog.clear()
        event = read(ada.use("roll"))
        context = interactions.InteractionContext(event, Broken())
        await supervisor.run(work, context, name="/roll")
        assert caplog.records


async def test_a_person_who_cannot_be_told_does_not_stop_the_bot(
    discord, rest, ada, caplog
) -> None:
    caplog.set_level(logging.WARNING)
    context = interactions.InteractionContext(read(ada.use("roll")), rest)
    discord.refuse_next(404, 10062, "Unknown interaction")
    discord.refuse_next(404, 10062, "Unknown interaction")

    async def work() -> None:
        await context.respond("Too late")

    await interactions.Supervisor().run(work, context, name="/roll")

    assert "/roll failed" in caplog.text
    assert "could not tell the person" in caplog.text
    assert ada.tokens[-1] not in caplog.text
