"""What people read when somebody may not do something."""

from collections.abc import AsyncIterator
import json

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import models
from phobos import restful

HERE, SERVER, OWNER = 5, 20, 1
NOT_ALLOWED = (
    "I am not allowed to do this. I need a permission or a higher role."
)
ROLES = [
    {"id": "20", "name": "@everyone", "position": 0},
    {"id": "31", "name": "Cadets", "position": 1},
    {"id": "32", "name": "Pilots", "position": 2},
]
HOME = {"id": "20", "name": "Home", "owner_id": "1", "roles": ROLES}


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeREST]:
    async with fake_discord.FakeREST() as server:
        server.commands = [
            {"type": 1, "name": "ban", "description": "Ban somebody"}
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


def use(rest, person, *roles: int) -> interactions.InteractionContext:
    """Uses a slash command as somebody with these roles."""
    raw = person.use("ban")
    if "member" in raw:
        raw["member"]["roles"] = [str(role) for role in roles]
    event = events.decode(
        "INTERACTION_CREATE", json.dumps(raw).encode(), client=rest
    )
    assert isinstance(event, events.InteractionCreate)
    return interactions.InteractionContext(event, rest)


def member(rest, number: int, *roles: int) -> models.Member:
    raw = {"user": {"id": number}, "roles": [str(role) for role in roles]}
    return models.decode(
        json.dumps(raw).encode(), models.Member, client=rest, guild_id=SERVER
    )


def read(person) -> tuple[str, bool]:
    """Returns the answer, and whether it is private."""
    message = person.answer["message"]
    return message["content"], bool(message["flags"] & 1 << 6)


# Discord refuses the bot.


@pytest.mark.parametrize(
    ("refusal", "text"),
    [
        ((403, 50013), NOT_ALLOWED),
        ((403, 50001), NOT_ALLOWED),
        # Another reason is a mistake of the bot, and nobody can help it.
        ((403, 50007), "Something went wrong."),
        ((403, 0), "Something went wrong."),
        ((404, 10007), "Something went wrong."),
        ((400, 50035), "Something went wrong."),
    ],
)
async def test_the_person_reads_that_the_bot_may_not_do_it(
    discord, rest, ada, refusal, text
) -> None:
    context = use(rest, ada)

    async def work() -> None:
        discord.refuse_next(*refusal, "Private reason")
        await member(rest, 7).ban()

    await interactions.Supervisor().run(work, context, name="/ban")

    assert read(ada) == (text, True)


async def test_the_log_says_what_discord_refused(
    discord, rest, ada, caplog
) -> None:
    async def work() -> None:
        discord.refuse_next(403, 50013, "Missing Permissions")
        await member(rest, 7).ban()

    await interactions.Supervisor().run(work, use(rest, ada), name="/ban")

    (record,) = caplog.records
    assert record.message == "/ban failed"
    assert "Missing Permissions" in str(record.exc_info[1])


async def test_a_handler_of_your_own_still_wins(
    discord, rest, ada, caplog
) -> None:
    supervisor = interactions.Supervisor()
    context = use(rest, ada)

    async def explain(context: interactions.Context, error: Exception) -> None:
        assert isinstance(error, errors.ForbiddenError)
        await context.respond("Ask Bob for the permission.")

    async def work() -> None:
        discord.refuse_next(403, 50013, "Missing Permissions")
        await member(rest, 7).ban()

    supervisor.error_handler = explain
    await supervisor.run(work, context, name="/ban")

    assert read(ada) == ("Ask Bob for the permission.", False)
    assert caplog.records == []


@pytest.mark.parametrize("fails", ["not", "again", "in its own way"])
async def test_the_sentence_is_about_the_first_error(
    discord, rest, ada, fails
) -> None:
    supervisor = interactions.Supervisor()
    context = use(rest, ada)

    async def note(context: interactions.Context, error: Exception) -> None:
        # It writes a log of its own, and forgets the person.
        if fails == "again":
            raise error
        if fails != "not":
            raise KeyError(fails)

    async def work() -> None:
        discord.refuse_next(403, 50013, "Missing Permissions")
        await member(rest, 7).ban()

    supervisor.error_handler = note
    await supervisor.run(work, context, name="/ban")

    assert read(ada) == (NOT_ALLOWED, True)


async def test_when_the_answer_itself_is_refused_nothing_else_breaks(
    discord, rest, ada, caplog
) -> None:
    # In chat, the bot may be allowed to read, but not to write.
    raw = json.dumps(ada.write("!ban")).encode()
    event = events.decode("MESSAGE_CREATE", raw, client=rest)
    assert isinstance(event, events.MessageCreate)
    context = chat.ChatContext(event, rest)

    async def work() -> None:
        await context.respond("Hello")

    for _ in range(3):  # The answer, and both sentences.
        discord.refuse_next(403, 50013, "Missing Permissions")
    await interactions.Supervisor().run(work, context, name="!ban")

    assert len(discord.channels[HERE]) == 1
    assert [record.levelname for record in caplog.records] == [
        "ERROR",
        "WARNING",
        "WARNING",
    ]


# `check_rank`.


async def rank(discord, rest, context, who) -> str:
    """Returns what the person reads, or nothing."""
    discord.reply_next(HOME)
    try:
        await context.check_rank(who)
    except errors.CheckFailedError as error:
        return str(error)
    return ""


async def test_only_somebody_above_gets_through(discord, rest, ada) -> None:
    cadet, pilot = member(rest, 7, 31), member(rest, 8, 31, 32)
    below = "You can only do this to somebody who stands below you."

    for mine, who, text in (
        ([32], cadet, ""),
        ([31, 32], cadet, ""),
        ([32], pilot, below),
        ([31], pilot, below),
        ([], cadet, below),
        ([32], member(rest, OWNER), below),
        ([32], member(rest, ada.id), below),  # They themselves.
    ):
        assert await rank(discord, rest, use(rest, ada, *mine), who) == text
    assert len(discord.calls) == 7  # One for each.
    assert {call.path for call in discord.calls} == {"/guilds/20"}


async def test_a_role_must_be_below_too(discord, rest, ada) -> None:
    cadets, pilots = (models.convert(raw, models.Role) for raw in ROLES[1:])
    context = use(rest, ada, 32)

    assert await rank(discord, rest, context, cadets) == ""
    assert await rank(discord, rest, context, pilots) == (
        "You can only do this to a role below your highest one."
    )


async def test_the_owner_may_do_it_without_any_role(discord, rest) -> None:
    owner = fake_discord.FakePerson(discord)
    owner.id = OWNER

    text = await rank(discord, rest, use(rest, owner), member(rest, 8, 32))

    assert text == ""


async def test_nobody_has_a_rank_in_a_direct_message(discord, rest) -> None:
    eve = fake_discord.FakePerson(discord, guild_id=None)

    with pytest.raises(errors.CheckFailedError, match="only works in a"):
        await use(rest, eve).check_rank(member(rest, 7))

    assert discord.calls == []


@pytest.mark.parametrize(
    "server", [None, HOME | {"roles": []}, HOME | {"owner_id": None}]
)
async def test_without_an_answer_from_discord_nobody_gets_through(
    discord, rest, ada, server
) -> None:
    context = use(rest, ada, 32)
    if server is None:
        discord.refuse_next(403, 50001, "Missing Access")
    else:
        discord.reply_next(server)

    with pytest.raises(errors.PhobosError):
        await context.check_rank(member(rest, 7))


async def test_the_person_reads_the_refusal(
    discord, rest, ada, caplog
) -> None:
    context = use(rest, ada, 31)
    done: list[str] = []

    async def work() -> None:
        discord.reply_next(HOME)
        await context.check_rank(member(rest, 8, 32))
        done.append("ban")

    await interactions.Supervisor().run(work, context, name="/ban")

    assert read(ada) == (
        "You can only do this to somebody who stands below you.",
        True,
    )
    assert (done, caplog.records) == ([], [])
