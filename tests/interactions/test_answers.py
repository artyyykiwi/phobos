"""What `respond` returns reaches one answer, and never another one."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import json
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

PRIVATE = 1 << 6
HERE = 5


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        server.commands = [
            {"type": 1, "name": "roll", "description": "Roll a die"}
        ]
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
    """Makes Phobos ask for more time almost at once."""
    monkeypatch.setattr(contexts, "PATIENCE", 0.01)


def read(raw: dict, rest=None) -> events.InteractionCreate:
    event = events.decode(
        "INTERACTION_CREATE", json.dumps(raw).encode(), client=rest
    )
    assert isinstance(event, events.InteractionCreate)
    return event


def use(rest, person) -> interactions.InteractionContext:
    """Uses a slash command."""
    return interactions.InteractionContext(
        read(person.use("roll"), rest), rest
    )


def click(
    rest, person, discord, *, flags: int = 0
) -> interactions.InteractionContext:
    """Clicks a button on a message in the channel."""
    discord.fill(HERE, 1)
    message = discord.channels[HERE][-1] | {"flags": flags}
    return interactions.InteractionContext(
        read(person.click("yes", message), rest), rest
    )


def later(discord) -> list[tuple[str, bool]]:
    """Returns every later message, and whether it is private."""
    return [
        (one["content"], bool(one["flags"] & PRIVATE))
        for one in discord.channels[0]
    ]


async def thinking(discord, person) -> None:
    """Waits until the person sees that the bot is thinking."""
    await fake_discord.until(
        lambda: person.tokens[-1] in discord.answers, seconds=5
    )


# Each answer is its own message.


async def test_the_example_from_the_docs(discord, rest, ada) -> None:
    context = use(rest, ada)

    answer = await context.respond("Working ...")
    assert isinstance(answer, interactions.Answer)
    assert len(discord.calls) == 1  # The answer itself costs nothing.
    await answer.edit("Finished.")
    assert ada.answer["message"]["content"] == "Finished."
    await answer.delete()

    assert ada.answer["message"] is None


@pytest.mark.parametrize("private", [True, False])
async def test_every_answer_reaches_only_its_own_message(
    discord, rest, ada, private
) -> None:
    context = use(rest, ada)

    one = await context.respond("One", private=private)
    two = await context.respond("Two", private=not private)
    three = await context.respond("Three", private=private)
    await two.edit("Two!")
    await three.edit("Three!")
    await one.edit("One!")

    assert ada.answer["message"]["content"] == "One!"
    assert later(discord) == [("Two!", not private), ("Three!", private)]

    await two.delete()
    assert ada.answer["message"]["content"] == "One!"
    assert later(discord) == [("Three!", private)]
    await one.delete()
    assert ada.answer["message"] is None
    assert later(discord) == [("Three!", private)]


async def test_an_edit_takes_the_same_words_as_respond(
    discord, rest, ada
) -> None:
    answer = await use(rest, ada).respond("Sure?")
    card = layouts.Embed("Title")
    yes = models.Button(label="Yes", custom_id="yes")

    await answer.edit(card, components=[yes])

    message = ada.answer["message"]
    assert message["embeds"][0]["title"] == "Title"
    assert message["components"][0]["components"][0]["label"] == "Yes"
    assert message["content"] == ""
    await answer.edit("Ping @everyone <@6>")
    assert discord.pings == ["users:6"]


async def test_an_edit_that_discord_would_refuse_changes_nothing(
    discord, rest, ada
) -> None:
    answer = await use(rest, ada).respond("Sure?")
    poll = layouts.Poll("Why?", ["So"])

    for message, parts, text in (
        ("x" * 2001, {}, "2001"),
        ("Yes", {"silent": True}, "silent"),
        ("Yes", {"poll": poll}, "poll"),
    ):
        with pytest.raises(errors.InvalidMessageError, match=text):
            await answer.edit(message, **parts)
    with pytest.raises(ValueError, match="Did you mean embeds"):
        await answer.edit("Yes", embed=layouts.Embed("x"))

    assert len(discord.calls) == 1


async def test_the_message_of_an_answer_can_do_more(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    first = await (await context.respond("Tea?")).fetch_message()
    second = await (await context.respond("Coffee?")).fetch_message()
    await second.react("\N{HOT BEVERAGE}")

    assert (first.content, second.content) == ("Tea?", "Coffee?")
    assert first.id != second.id
    assert discord.reactions == [(second.id, "\N{HOT BEVERAGE}")]


async def test_a_private_answer_can_be_fetched_too(discord, rest, ada) -> None:
    context = use(rest, ada)

    for answer in (
        await context.respond("One", private=True),
        await context.respond("Two", private=True),
    ):
        message = await answer.fetch_message()
        assert models.MessageFlags.EPHEMERAL in message.flags


# After "thinking".


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("wanted", [True, False])
async def test_an_answer_in_the_place_of_thinking_is_the_right_one(
    discord, rest, ada, before, wanted
) -> None:
    context = use(rest, ada)
    context.is_private = before

    async with context.watch():
        await thinking(discord, ada)
        first = await context.respond("One", private=wanted)
        second = await context.respond("Two", private=wanted)
        await second.edit("Two!")
        await first.edit("One!")
        assert (await first.fetch_message()).content == "One!"
        await context.update("One!!")
        assert (await first.fetch_message()).content == "One!!"

    if before is wanted:
        assert ada.answer["message"]["content"] == "One!!"
        assert later(discord) == [("Two!", wanted)]
    else:
        assert ada.answer["message"] is None
        assert later(discord) == [("One!!", wanted), ("Two!", wanted)]
    assert any("One" in text for text in discord.public) is not wanted


@pytest.mark.usefixtures("quick")
async def test_an_edit_waits_for_the_answer_before_it(
    discord, rest, ada
) -> None:
    context = use(rest, ada)
    discord.lag_next(0.05)  # "Thinking" is still on its way.

    async with context.watch():
        await fake_discord.until(lambda: discord.calls)

        async def work() -> None:
            answer = await context.respond("One")
            await asyncio.gather(
                answer.edit("Two"), answer.edit("Three"), context.update("4")
            )

        await asyncio.gather(work(), context.respond("Beside it"))

    assert ada.answer["message"]["content"] == "4"
    assert later(discord) == [("Beside it", False)]
    calls = [call.method for call in discord.calls]
    assert calls == ["POST", "PATCH", "POST", "PATCH", "PATCH", "PATCH"]


@pytest.mark.usefixtures("quick")
async def test_a_deleted_answer_does_not_bring_thinking_back(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    async with context.watch():
        await (await context.respond("One")).delete()
        await asyncio.sleep(0.05)  # Longer than the patience.

    assert ada.answer["type"] == 4
    assert len(discord.calls) == 2


@pytest.mark.usefixtures("quick")
async def test_a_deletion_and_thinking_at_the_same_moment(
    discord, rest, ada
) -> None:
    context = use(rest, ada)
    discord.lag_next(0.05)

    async with context.watch():
        await fake_discord.until(lambda: discord.calls)
        assert discord.answers == {}  # "Thinking" is still on its way.
        # There is no answer yet, whatever people see right now.
        with pytest.raises(errors.CommandError, match="no first answer"):
            await context.delete()
        await context.respond("One")

    assert ada.answer["message"]["content"] == "One"


# `context.delete`.


async def test_delete_takes_back_the_first_answer(discord, rest, ada) -> None:
    context = use(rest, ada)

    await context.respond("One")
    await context.respond("Two")
    await context.delete()

    assert ada.answer["message"] is None
    assert later(discord) == [("Two", False)]


@pytest.mark.usefixtures("quick")
async def test_delete_finds_the_first_answer_after_thinking_went_away(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    async with context.watch():
        await thinking(discord, ada)
        await context.respond("One", private=True)
        await context.respond("Two")
        await context.delete()

    assert later(discord) == [("Two", False)]


async def test_after_a_deletion_the_next_answer_is_the_first_one(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    first = await context.respond("One")
    await context.delete()
    await context.update("Two")
    await context.update("Three")
    assert later(discord) == [("Three", False)]
    await context.delete()
    assert later(discord) == []

    # The old one stays what it was, and never becomes another one.
    await context.respond("Four")
    for call in (first.edit("Five"), first.delete(), first.fetch_message()):
        with pytest.raises(errors.NotFoundError):
            await call
    assert later(discord) == [("Four", False)]


async def test_an_answer_that_deletes_itself_makes_room_too(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    first = await context.respond("One")
    second = await context.respond("Two")
    await second.delete()
    await context.update("One!")
    assert ada.answer["message"]["content"] == "One!"
    await first.delete()
    await context.update("Three")

    assert later(discord) == [("Three", False)]


async def test_without_an_answer_there_is_nothing_to_delete(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    with pytest.raises(errors.CommandError, match=r"context\.respond"):
        await context.delete()
    assert discord.calls == []
    assert not context.is_answered

    await context.respond("One")
    await context.delete()
    with pytest.raises(errors.CommandError, match="no first answer"):
        await context.delete()


async def test_a_command_can_end_without_a_word(
    discord, rest, ada, caplog
) -> None:
    context = use(rest, ada)

    async def work() -> None:
        await context.respond("Working ...", private=True)
        await context.delete()

    await interactions.Supervisor().run(work, context, name="/roll")

    assert ada.answer["message"] is None
    assert later(discord) == []
    assert caplog.records == []


# A click.


@pytest.mark.parametrize("flags", [0, PRIVATE])
async def test_a_button_can_close_its_message(
    discord, rest, ada, caplog, flags
) -> None:
    context = click(rest, ada, discord, flags=flags)

    await interactions.Supervisor().run(context.delete, context, name="close")

    assert context.is_answered
    assert ada.answer["type"] == 6
    assert ada.answer["message"] is None
    assert discord.channels[HERE] == []
    assert caplog.records == []


@pytest.mark.usefixtures("quick")
async def test_a_slow_button_can_close_its_message_too(
    discord, rest, ada
) -> None:
    context = click(rest, ada, discord)

    async with context.watch():
        await thinking(discord, ada)
        await context.delete()

    assert discord.channels[HERE] == []
    assert [call.method for call in discord.calls] == ["POST", "DELETE"]


async def test_after_a_click_delete_is_about_the_message_with_the_button(
    discord, rest, ada
) -> None:
    context = click(rest, ada, discord)

    answer = await context.respond("Only for you", private=True)
    await answer.edit("Really")
    await context.update("New")
    assert ada.answer["message"]["content"] == "New"
    assert later(discord) == [("Really", True)]
    await context.delete()

    assert ada.answer["message"] is None
    assert later(discord) == [("Really", True)]
    await answer.edit("Still here")
    assert later(discord) == [("Still here", True)]


async def test_an_update_never_replaces_a_message_that_was_closed(
    discord, rest, ada
) -> None:
    # The old message was private. A new one would be for everybody.
    context = click(rest, ada, discord, flags=PRIVATE)

    await context.delete()
    with pytest.raises(errors.NotFoundError):
        await context.update("My secret")
    with pytest.raises(errors.NotFoundError):
        await context.delete()
    await context.respond("For all")

    assert later(discord) == [("For all", False)]
    assert discord.public == ["For all"]


async def test_a_form_can_close_the_message_that_it_came_from(
    discord, rest, ada
) -> None:
    discord.fill(HERE, 1)
    raw = ada.click("yes", discord.channels[HERE][-1]) | {"type": 5}
    discord.interactions[ada.tokens[-1]].kind = 5
    context = interactions.InteractionContext(read(raw, rest), rest)

    await context.delete()

    assert discord.channels[HERE] == []


# Nobody else reads what is private.


@pytest.mark.usefixtures("quick")
@pytest.mark.parametrize("fails", [True, False])
@pytest.mark.parametrize("thinks", [True, False])
@pytest.mark.parametrize("between", [True, False])
async def test_after_a_private_answer_an_update_stays_private(
    discord, rest, fails, thinks, between
) -> None:
    ada = fake_discord.FakePerson(discord, channel_id=HERE)
    context = use(rest, ada)

    async with context.watch() if thinks else contextlib.nullcontext():
        if thinks:
            await thinking(discord, ada)
            discord.public.clear()  # Everybody sees that it thinks.
        if fails:
            # While it is thinking, that goes away first.
            discord.accidents.extend([fake_rest.Accident()] * thinks)
            discord.refuse_next(400, 50035, "Invalid Form Body")
            with pytest.raises(errors.HTTPError):
                await context.respond("My secret", private=True)
        else:
            await context.respond("My secret", private=True)
            await context.delete()
        if between:
            public = await context.respond("For all")
        await context.update("My secret, again")
        await context.update("My last secret")
        if between:
            await public.edit("For all!")

    everybody = ["For all", "For all!"] if between else []
    assert discord.public == everybody
    first = ada.answer["message"]
    texts = later(discord)
    if first is not None:
        texts.append((first["content"], bool(first["flags"] & PRIVATE)))
    assert sorted(texts) == sorted(
        [("My last secret", True)] + [("For all!", False)] * between
    )


async def test_a_public_answer_in_between_is_not_the_first_one(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    await context.respond("My secret", private=True)
    await context.delete()
    public = await context.respond("For all")
    with pytest.raises(errors.CommandError, match="delete what it returned"):
        await context.delete()
    await public.delete()

    assert later(discord) == []


async def test_a_public_answer_that_fails_too_can_be_tried_again(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    for private in (True, False):
        discord.refuse_next(400, 50035, "Invalid Form Body")
        with pytest.raises(errors.HTTPError):
            await context.respond("One", private=private)
    await context.respond("Two")

    assert ada.answer["message"]["content"] == "Two"
    assert later(discord) == []


async def test_after_a_public_answer_an_update_stays_public(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    await context.respond("One")
    await context.delete()
    await context.update("Two")

    assert discord.public == ["One", "Two"]


@pytest.mark.usefixtures("quick")
async def test_no_way_of_a_private_answer_leads_to_a_public_message(
    discord, rest, ada
) -> None:
    context = use(rest, ada)

    async with context.watch():
        await thinking(discord, ada)  # Everybody sees this.
        secret = await context.respond("Secret 1", private=True)
        public = await context.respond("For all")
        await secret.edit("Secret 2")
        await secret.delete()
        with pytest.raises(errors.NotFoundError):
            await secret.edit("Secret 3")
        # The first answer is gone. This one must not take the public
        # one, and it must be as private as the first.
        await context.update("Secret 4")
        await public.edit("For all!")

    assert discord.public == ["", "For all", "For all!"]
    assert later(discord) == [("For all!", False), ("Secret 4", True)]


# After 15 minutes.


async def test_the_end_of_the_token_is_a_clear_error(
    discord, rest, ada, caplog
) -> None:
    context = use(rest, ada)
    first = await context.respond("One")
    second = await context.respond("Two", private=True)
    discord.ended.add(ada.tokens[-1])

    for work in (
        lambda: first.edit("Late"),
        first.delete,
        first.fetch_message,
        lambda: second.edit("Late"),
        second.delete,
        second.fetch_message,
        lambda: context.respond("Late"),
        lambda: context.update("Late"),
        context.delete,
    ):
        with pytest.raises(errors.UnauthorizedError) as caught:
            await work()
        assert "works for 15 minutes" in str(caught.value)
        assert "RESTClient.send" in str(caught.value)
        assert "DISCORD_TOKEN" not in str(caught.value)
        assert ada.tokens[-1] not in str(caught.value)

    # The bot's own token is still fine, so all other calls go on.
    sent = await rest.send(HERE, "Later")
    await sent.edit("Much later")
    assert discord.channels[HERE][-1]["content"] == "Much later"
    assert caplog.records == []


# Code that was written before.


class ListContext(interactions.Context):
    """A kind of context whose `send` returns nothing."""

    def __init__(self) -> None:
        super().__init__(user=models.User(id=models.Snowflake(7)))
        self.sent: list[str] = []

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self.sent.append(message.content)

    @override
    async def change(self, message: layouts.Message) -> None:
        self.sent[-1] = message.content

    @override
    async def fetch_permissions(self) -> permissions.Permissions:
        return permissions.Permissions(0)


async def test_a_context_that_returns_nothing_still_answers(caplog) -> None:
    context = ListContext()

    answer = await context.respond("One")
    await context.update("Two")

    assert context.sent == ["Two"]
    assert context.is_answered
    assert (context.message, context.locale) == (None, None)
    for work in (
        lambda: answer.edit("Three"),
        answer.delete,
        answer.fetch_message,
    ):
        with pytest.raises(
            errors.NotConnectedError,
            match=r"ListContext\.send returned nothing.*interactions\.Answer",
        ):
            await work()
    assert context.sent == ["Two"]


async def test_a_context_can_return_an_answer_of_its_own() -> None:
    class Line(interactions.Answer):
        """One line of a list."""

        def __init__(self, lines: list[str]) -> None:
            self.lines, self.place = lines, len(lines) - 1

        @override
        async def change(self, message: layouts.Message) -> None:
            self.lines[self.place] = message.content

        @override
        async def delete(self) -> None:
            self.lines[self.place] = ""

        @override
        async def fetch_message(self) -> models.Message:
            raise NotImplementedError

    class Lines(ListContext):
        @override
        async def send(
            self, message: layouts.Message, *, private: bool
        ) -> Line:
            await super().send(message, private=private)
            return Line(self.sent)

    context = Lines()

    one = await context.respond("One")
    two = await context.respond("Two")
    await one.edit("One!", mentions=layouts.Mentions())
    with pytest.raises(errors.InvalidMessageError, match="2001"):
        await one.edit("x" * 2001)  # Nobody has to check that again.
    await two.delete()

    assert context.sent == ["One!", ""]


async def test_an_older_context_says_what_it_cannot_do() -> None:
    context = ListContext()

    for work in (
        context.delete,
        context.fetch_channel,
        context.fetch_own_permissions,
    ):
        with pytest.raises(
            errors.NotConnectedError,
            match=rf"ListContext has no {work.__name__}",
        ):
            await work()


class OldCalls:
    """The calls that answers needed in 0.0.3."""

    def __init__(self) -> None:
        self.log: list[object] = []

    async def create_answer(
        self, interaction_id, token, kind, data=None, *, private=False
    ) -> None:
        self.log.append(("create", data.content))

    async def edit_answer(
        self, application_id, token, message, *, message_id=None
    ) -> None:
        self.log.append(("edit", message.content, message_id))

    async def delete_answer(self, application_id, token) -> None:
        self.log.append("delete")

    async def send_follow_up(
        self, application_id, token, message, *, private=False
    ) -> None:
        self.log.append(("send", message.content))


async def test_calls_of_your_own_still_answer(ada) -> None:
    rest = OldCalls()
    context = interactions.InteractionContext(read(ada.use("roll")), rest)

    first = await context.respond("One")
    second = await context.respond("Two")
    await first.edit("One!")
    await context.update("One!!")
    await context.delete()
    assert rest.log == [
        ("create", "One"),
        ("send", "Two"),
        ("edit", "One!", None),
        ("edit", "One!!", None),
        "delete",
    ]

    # It returned nothing. So this must not reach the first answer.
    rest.log.clear()
    for work in (
        lambda: second.edit("x"),
        second.delete,
        second.fetch_message,
    ):
        with pytest.raises(
            errors.NotConnectedError,
            match=r"OldCalls\.send_follow_up returned nothing",
        ):
            await work()
    with pytest.raises(AttributeError, match="no attribute 'get_answer'"):
        await first.fetch_message()
    assert rest.log == []


# What the context knows.


async def test_a_context_knows_the_message_the_language_and_the_channel(
    discord, rest, ada
) -> None:
    command, button = use(rest, ada), click(rest, ada, discord)

    assert command.message is None
    assert button.message is not None
    assert button.message.content == "1"
    assert command.locale is models.Locale.ENGLISH_US
    channel = await command.fetch_channel()
    assert channel.id == HERE
    assert discord.calls == []  # Discord has sent all of it.

    await channel.send("For everybody")
    assert discord.channels[HERE][-1]["content"] == "For everybody"


@pytest.mark.usefixtures("quick")
async def test_somebody_who_gives_up_leaves_nothing_locked(
    discord, rest, ada
) -> None:
    context = use(rest, ada)
    answer = await context.respond("One")
    discord.lag_next(1)

    slow = asyncio.create_task(answer.edit("Two"))
    waits = asyncio.create_task(answer.delete())
    await fake_discord.until(lambda: len(discord.calls) == 2)
    for task in (waits, slow):
        task.cancel()
    await asyncio.wait([slow, waits])
    await answer.edit("Three")

    assert slow.cancelled()
    assert waits.cancelled()
    assert ada.answer["message"]["content"] == "Three"


async def test_without_a_channel_the_person_reads_that(rest, ada) -> None:
    raw = ada.use("roll")
    del raw["channel"]
    context = interactions.InteractionContext(read(raw), rest)

    with pytest.raises(errors.CheckFailedError, match="works in a channel"):
        await context.fetch_channel()


async def test_discord_has_sent_what_the_bot_may_do(
    discord, rest, ada
) -> None:
    raw = ada.use("roll") | {"app_permissions": str(1 << 2)}
    context = interactions.InteractionContext(read(raw), rest)

    mine = await context.fetch_own_permissions()

    assert mine == permissions.Permissions.BAN_MEMBERS
    assert discord.calls == []
