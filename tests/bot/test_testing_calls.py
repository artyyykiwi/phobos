"""A test can read what a command asked of Discord."""

import datetime
import inspect
from typing import Any

import pytest

from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful
from phobos import testing
from phobos.testing import calls

ADA = models.Member(user=models.User(id=7, username="ada"))


@commands.command()
async def ban(
    context: interactions.Context, member: models.Member, reason: str = ""
) -> None:
    """Ban someone."""
    await member.ban(reason=reason or None, delete_message_seconds=60)
    await context.respond(f"{member.display_name} is gone.")


async def test_the_example_from_the_docs() -> None:
    moderator = testing.FakeContext(guild_id=20)

    answers = await testing.run(ban, moderator, member=ADA, reason="spam")

    assert answers[0].content == "ada is gone."
    assert moderator.rest.calls == [
        testing.Call(
            name="create_guild_ban",
            arguments=(20, 7),
            options={"reason": "spam", "delete_message_seconds": 60},
        )
    ]


async def test_what_a_command_leaves_out_is_not_there() -> None:
    @commands.command()
    async def quiet(
        context: interactions.Context, member: models.Member
    ) -> None:
        """Let someone speak again."""
        await member.timeout(None)

    moderator = testing.FakeContext()

    await testing.run(quiet, moderator, member=ADA)

    # None is a value here, but there is no reason.
    (call,) = moderator.rest.calls
    assert call.options == {"communication_disabled_until": None}


async def test_a_mention_in_chat_is_a_member_too() -> None:
    moderator = testing.FakeContext(guild_id=20)

    answers = await testing.say("!ban <@7> spam", ban, context=moderator)

    assert answers == ["person7 is gone."]
    (call,) = moderator.rest.calls
    assert (call.name, call.arguments) == ("create_guild_ban", (20, 7))
    assert call.options["reason"] == "spam"


async def test_a_message_can_mention_several_members() -> None:
    @commands.command()
    async def keep(
        context: interactions.Context, one: models.Member, other: models.Member
    ) -> None:
        """Kick the other one."""
        await other.kick()

    moderator = testing.FakeContext(guild_id=20)

    await testing.say("!keep <@8> <@!7>", keep, context=moderator)

    (call,) = moderator.rest.calls
    assert (call.name, call.arguments) == ("remove_guild_member", (20, 7))


@pytest.mark.parametrize("text", ["!ban 7", "!ban ada", "!ban <@7"])
async def test_text_that_mentions_nobody_is_explained(text) -> None:
    moderator = testing.FakeContext()

    (answer,) = await testing.say(text, ban, context=moderator)

    assert "`member` must be" in answer
    assert "!ban <member> [reason]" in answer
    assert moderator.rest.calls == []


async def test_nobody_is_a_member_in_a_direct_message() -> None:
    alone = testing.FakeContext(guild_id=None)

    (answer,) = await testing.say("!ban <@7>", ban, context=alone)

    assert "`member` must be a mention of someone who is in this" in answer


async def test_an_id_is_no_member() -> None:
    with pytest.raises(errors.BadValueError, match="a person from this serv"):
        await testing.run(ban, member=7)


async def test_the_person_who_asks_can_get_a_direct_message() -> None:
    @commands.command()
    async def remind(context: interactions.Context) -> None:
        """Write to me."""
        await context.user.send("Now!")

    ada = testing.FakeContext()
    await testing.run(remind, ada)

    asked, sent = ada.rest.calls
    assert asked.name == "open_direct_message"
    assert asked.arguments == (ada.user.id,)
    assert sent.name == "send"
    assert sent.arguments[1] == "Now!"


async def test_a_test_says_what_discord_answers() -> None:
    boss = testing.FakeContext(guild_id=20)
    guild = boss.rest.connect(models.Guild(id=20))

    @commands.command()
    async def team(
        context: interactions.Context, member: models.Member, name: str
    ) -> None:
        """Make a role for someone."""
        role = await guild.create_role(name=name)
        await member.add_role(role)
        await role.edit(hoist=True)
        names = [each.name for each in await guild.fetch_roles()]
        async for ban in guild.fetch_bans():
            names.append(ban.user.username)
        await context.respond(", ".join(names))

    boss.rest.answers |= {
        "create_guild_role": models.Role(id=50, name="Red"),
        "get_guild_roles": [models.Role(id=50, name="Red")],
        "guild_bans": [models.Ban(user=models.User(id=8, username="bob"))],
    }
    answers = await testing.run(team, boss, member=ADA, name="Red")

    assert answers[0].content == "Red, bob"
    assert [call.name for call in boss.rest.calls] == [
        "create_guild_role",
        "add_guild_member_role",
        "modify_guild_role",
        "get_guild_roles",
        "guild_bans",
    ]
    # The new role belongs to the server of the test.
    assert boss.rest.calls[2].arguments == (20, 50)


EVE = models.User(id=8, username="eve")
MESSAGE = models.Message(id=9, channel_id=3, author=EVE)


async def test_everything_in_an_answer_can_act() -> None:
    boss = testing.FakeContext(guild_id=20)
    guild = boss.rest.connect(models.Guild(id=20))
    channel = boss.rest.connect(models.Channel(id=3))
    boss.rest.answers |= {
        "get_guild_roles": [models.Role(id=50)],
        "search_guild_members": (ADA,),
        "guild_bans": [models.Ban(user=EVE)],
        "channel_pins": [models.MessagePin(message=MESSAGE)],
        "list_active_guild_threads": models.ThreadList(
            threads=(models.Channel(id=30),)
        ),
    }

    (role,) = await guild.fetch_roles()
    await role.delete()
    (member,) = await guild.search_members("a")
    await member.kick()
    async for ban in guild.fetch_bans():
        await guild.unban(ban.user)
        await ban.user.send("Welcome back")
    async for pin in channel.fetch_pins():
        await pin.message.unpin()
    active = await guild.fetch_active_threads()
    await active.threads[0].join()

    acted = [call for call in boss.rest.calls if call.arguments != (20,)]
    assert [(call.name, call.arguments) for call in acted] == [
        ("delete_guild_role", (20, 50)),
        ("remove_guild_member", (20, 7)),
        ("remove_guild_ban", (20, 8)),
        ("open_direct_message", (8,)),
        ("send", (1, "Welcome back")),
        ("channel_pins", (3,)),
        ("unpin_message", (3, 9)),
        ("join_thread", (30,)),
    ]


async def test_everything_in_an_event_can_act() -> None:
    rest = testing.FakeRESTClient()

    made = rest.connect(
        events.GuildRoleCreate(guild_id=20, role=models.Role(id=50))
    )
    await made.role.delete()
    chunk = rest.connect(
        events.GuildMembersChunk(
            guild_id=21, members=(ADA,), chunk_index=0, chunk_count=1
        )
    )
    await chunk.members[0].kick()

    assert [call.arguments for call in rest.calls] == [(20, 50), (21, 7)]


async def test_several_objects_can_be_connected_at_once() -> None:
    rest = testing.FakeRESTClient(guild_id=20)

    first, second = rest.connect([models.Role(id=1), models.Role(id=2)])
    await first.delete()
    await second.delete()

    assert [call.arguments for call in rest.calls] == [(20, 1), (20, 2)]


async def test_an_answer_for_no_call_is_loud() -> None:
    @commands.command()
    async def team(context: interactions.Context) -> None:
        """Send a message, or say that it did not work."""
        try:
            await context.user.send("hi")
        except errors.PhobosError:
            await context.respond("Sorry.")

    boss = testing.FakeContext()
    boss.rest.answers["create_role"] = models.Role(id=50)

    with pytest.raises(ValueError, match="'create_role'") as caught:
        await testing.run(team, boss)

    assert "Did you mean create_guild_role?" in str(caught.value)


@pytest.mark.parametrize(
    ("ask", "name"),
    [
        (lambda guild: guild.fetch_member(7), "get_guild_member"),
        (lambda guild: guild.fetch_roles(), "get_guild_roles"),
        (lambda guild: guild.fetch_emojis(), "list_guild_emojis"),
        (lambda guild: guild.search_members("a"), "search_guild_members"),
        (lambda guild: anext(guild.fetch_bans()), "guild_bans"),
    ],
)
async def test_a_question_without_an_answer_is_loud(ask, name) -> None:
    rest = testing.FakeRESTClient(guild_id=20)
    guild = rest.connect(models.Guild(id=20))

    with pytest.raises(ValueError, match="gives no answer") as caught:
        await ask(guild)

    assert f'answers["{name}"] = ' in str(caught.value)


async def test_the_messages_around_another_need_an_answer_too() -> None:
    rest = testing.FakeRESTClient()
    channel = rest.connect(models.Channel(id=1))

    with pytest.raises(ValueError, match="gives no answer"):
        await channel.fetch_messages_around(5)


async def test_a_call_shows_only_what_the_command_wrote() -> None:
    rest = testing.FakeRESTClient()
    channel = rest.connect(models.Channel(id=1))
    rest.answers["history"] = []

    await channel.send("Hi")
    await channel.send("", stickers=[7], tts=True)
    async for _ in channel.history(after=5):
        pytest.fail("There is no message.")

    assert [call.options for call in rest.calls] == [
        {},
        {"stickers": [7], "tts": True},
        {"after": 5},
    ]


async def test_a_command_that_needs_the_missing_answer_says_which() -> None:
    @commands.command()
    async def team(
        context: interactions.Context, member: models.Member
    ) -> None:
        """Make a role for someone."""
        guild = await context.fetch_guild()
        await member.kick()
        role = await guild.create_role(name="Red")
        await member.add_role(role)

    with pytest.raises(ValueError, match="this is NoneType") as caught:
        await testing.run(team, member=ADA)

    (note,) = caught.value.__notes__
    assert "remove_guild_member, create_guild_role" in note
    assert 'context.rest.answers["remove_guild_member"] = ' in note


async def test_a_command_can_take_a_file() -> None:
    @commands.command()
    async def add(
        context: interactions.Context, picture: models.Attachment
    ) -> None:
        """Make an emoji."""
        data = await picture.read(most=256_000)
        guild = await context.fetch_guild(with_counts=True)
        await guild.create_emoji(name="cat", image=data)

    context = testing.FakeContext(guild_id=20)
    picture = models.Attachment(id=models.Snowflake(5), url="https://x")

    # Nobody loads a file without a need for it.
    with pytest.raises(ValueError, match=r'answers\["download"\]'):
        await testing.run(add, context, picture=picture)

    context.rest.answers["download"] = b"cat"
    await testing.run(add, context, picture=picture)

    assert context.rest.calls == [
        testing.Call(
            name="download",
            arguments=("https://x",),
            options={"most": 256_000},
        ),
        testing.Call(
            name="get_guild", arguments=(20,), options={"with_counts": True}
        ),
        testing.Call(
            name="create_guild_emoji",
            arguments=(20,),
            options={"name": "cat", "image": b"cat"},
        ),
    ]


async def test_another_error_gets_no_advice_about_answers() -> None:
    @commands.command()
    async def fail(
        context: interactions.Context, member: models.Member
    ) -> None:
        """Kick someone, and fail."""
        await member.kick()
        raise LookupError("no such song")

    with pytest.raises(LookupError) as caught:
        await testing.run(fail, member=ADA)

    assert not hasattr(caught.value, "__notes__")


async def test_a_command_can_change_its_server() -> None:
    @commands.command()
    async def rename(context: interactions.Context, name: str) -> None:
        """Rename the server and me."""
        guild = await context.fetch_guild()
        await guild.edit(name=name)
        assert context.member is not None
        await context.member.edit(nick=name)

    boss = testing.FakeContext(guild_id=20)
    alone = testing.FakeContext(guild_id=None)

    await testing.run(rename, boss, name="Red")
    (refused,) = await testing.run(rename, alone, name="Red")

    assert [(call.name, call.arguments) for call in boss.rest.calls] == [
        ("get_guild", (20,)),
        ("modify_guild", (20,)),
        ("modify_guild_member", (20, boss.user.id)),
    ]
    assert refused.content == "This only works in a server."
    assert alone.rest.calls == []


async def test_a_test_can_let_discord_refuse() -> None:
    @commands.command()
    async def kick(
        context: interactions.Context, member: models.Member
    ) -> None:
        """Kick someone."""
        try:
            await member.kick()
        except errors.ForbiddenError:
            await context.respond("I may not do that.")

    boss = testing.FakeContext()
    boss.rest.answers["remove_guild_member"] = errors.ForbiddenError(
        "DELETE /x", status=403, code=50013, text="Missing Permissions"
    )

    answers = await testing.run(kick, boss, member=ADA)

    assert answers[0].content == "I may not do that."


async def test_each_use_starts_with_an_empty_list() -> None:
    moderator = testing.FakeContext()

    await testing.run(ban, moderator, member=ADA)
    await testing.run(ban, moderator, member=ADA)

    assert len(moderator.rest.calls) == 1


async def test_a_message_for_a_handler_can_act() -> None:
    async def greet(event: events.MessageCreate) -> None:
        await event.respond(layouts.Message(content="Pong!"))
        await event.mentions[0].member.add_role(5)

        await event.member.add_role(6)

    ada = testing.FakeContext(guild_id=20)

    await greet(testing.message("hi <@7> <@!7>", ada))

    sent, given, own = ada.rest.calls
    assert sent.arguments[0] == ada.channel_id
    assert sent.arguments[1].content == "Pong!"
    assert given.arguments == (20, 7, 5)
    assert own.arguments == (20, ada.user.id, 6)


async def test_a_right_click_can_be_tested_too() -> None:
    @commands.message_command("Pin")
    async def pin(
        context: interactions.Context, message: models.Message
    ) -> None:
        await message.pin()

    moderator = testing.FakeContext()
    message = models.Message(
        id=9, channel_id=3, author=models.User(id=7, username="ada")
    )

    await pin.run(moderator, moderator.rest.connect(message))

    assert [call.name for call in moderator.rest.calls] == ["pin_message"]
    with pytest.raises(errors.NotConnectedError):
        await message.pin()


LONG = "x" * 3000


@pytest.mark.parametrize(
    "act",
    [
        lambda message: message.edit(LONG),
        lambda message: message.reply(LONG),
        lambda message: message.respond(layouts.Message(content=LONG)),
        lambda message: message.author.send(LONG),
        lambda message: message.author.send(" "),
    ],
)
async def test_a_message_that_discord_would_refuse_fails_in_a_test(
    act,
) -> None:
    @commands.command()
    async def write(context: interactions.Context) -> None:
        """Write something that is too long or empty."""
        await act(context.rest.connect(MESSAGE))
        await context.respond("Done.")

    ada = testing.FakeContext()

    with pytest.raises(errors.InvalidMessageError, match="would refuse"):
        await testing.run(write, ada)

    sent = [call.name for call in ada.rest.calls]
    assert sent in ([], ["open_direct_message"])  # Never the message.


async def test_a_post_in_a_forum_is_looked_at_too() -> None:
    rest = testing.FakeRESTClient(guild_id=20)
    forum = rest.connect(models.Channel(id=3))

    with pytest.raises(errors.InvalidMessageError, match="limit is 2000"):
        await forum.create_post("Title", LONG)
    with pytest.raises(errors.InvalidMessageError, match="stickers: 4"):
        await forum.create_post("Title", "x", stickers=[1, 2, 3, 4])
    await forum.create_post("Title", "", stickers=[7])

    (call,) = rest.calls
    assert call.arguments == (3, "Title", "")


async def test_a_call_with_parts_is_written_down_as_it_is() -> None:
    card = layouts.Embed("Curiosity")

    @commands.command()
    async def show(context: interactions.Context) -> None:
        """Write to me."""
        await context.user.send("Look", embeds=[card], silent=True)
        await context.user.send(card, silent=False, poll=None)

    ada = testing.FakeContext()
    await testing.run(show, ada)

    _, first, _, second = ada.rest.calls
    assert first.arguments[1] == "Look"
    assert first.options == {"embeds": [card], "silent": True}
    # Nothing here says more than the call without these words.
    assert second.arguments[1] == card
    assert second.options == {}


@pytest.mark.parametrize(
    ("parts", "kind", "problem"),
    [
        ({"embed": layouts.Embed("x")}, ValueError, "Did you mean embeds"),
        ({"applied_tags": [5]}, ValueError, "no argument 'applied_tags'"),
        ({"embeds": []}, errors.InvalidMessageError, "it is empty"),
        (
            {"embeds": [models.Embed(title="x")]},
            errors.InvalidMessageError,
            "came from Discord",
        ),
    ],
)
async def test_a_call_refuses_what_the_real_one_refuses(
    parts, kind, problem
) -> None:
    channel = testing.FakeContext().rest.connect(
        models.Channel(id=5, type=models.ChannelType.GUILD_TEXT)
    )

    with pytest.raises(kind, match=problem):
        await channel.send("", **parts)


async def test_a_wrong_word_shows_those_of_the_call_here_too() -> None:
    channel = testing.FakeContext().rest.connect(
        models.Channel(id=5, type=models.ChannelType.GUILD_TEXT)
    )
    wrong: Any = {"reference": 1}

    with pytest.raises(ValueError, match="Write reply_to= instead") as caught:
        await channel.send("Hi", **wrong)

    assert "send takes reply_to, stickers, tts, components" in str(
        caught.value
    )


async def test_an_edit_in_a_test_has_the_limits_of_an_edit() -> None:
    context = testing.FakeContext()
    message = testing.message("Hi", context=context)
    for part in ({"silent": True}, {"poll": layouts.Poll("Why?", ["So"])}):
        with pytest.raises(errors.InvalidMessageError):
            await message.edit("x", **part)
    assert context.rest.calls == []


def test_every_word_of_a_call_is_known_here() -> None:
    # A new option of the real client must not look like a wrong part.
    for name, words in calls._WITH_A_MESSAGE.items():
        real = inspect.signature(getattr(restful.RESTClient, name))
        assert words == {
            each.name
            for each in real.parameters.values()
            if each.kind is each.KEYWORD_ONLY
        }
        assert ("self", *calls._PLACES[name]) == tuple(
            each.name
            for each in real.parameters.values()
            if each.kind is each.POSITIONAL_OR_KEYWORD
        )


async def test_a_message_in_a_test_needs_no_text_either() -> None:
    context = testing.FakeContext()
    rest = context.rest.make_client(restful.RESTClient)
    card = layouts.Embed("Hi")
    context.rest.answers["start_forum_thread"] = None

    await rest.send(5, embeds=[card])
    await rest.send(5, message=card)
    await rest.send(channel_id=5, message=card)
    await rest.start_forum_thread(5, "Plans", embeds=[card])

    assert len(context.rest.calls) == 4
    for given in ({}, {"message": ""}, {"channel_id": 5}):
        with pytest.raises(errors.InvalidMessageError, match="it is empty"):
            await rest.send(*([] if "channel_id" in given else [5]), **given)
    assert len(context.rest.calls) == 4


# A time without a time zone.

NEW_YEAR = datetime.datetime(2027, 1, 1)
RULE = models.RecurrenceRule(
    start=NEW_YEAR, frequency=models.RecurrenceRuleFrequency.DAILY
)


async def test_a_time_without_a_time_zone_fails_in_a_test_too() -> None:
    """Otherwise the test is green, and the bot raises this error."""
    context = testing.FakeContext()

    @commands.command()
    async def calm(
        context: interactions.Context, member: models.Member, zone: bool
    ) -> None:
        """Quiet somebody."""
        until = NEW_YEAR.replace(tzinfo=datetime.UTC if zone else None)
        await member.timeout(until)
        await context.respond("Shh")

    with pytest.raises(ValueError, match="has no time zone"):
        await testing.run(calm, context, member=ADA, zone=False)
    assert context.rest.calls == []
    (answer,) = await testing.run(calm, context, member=ADA, zone=True)
    assert answer.content == "Shh"


@pytest.mark.parametrize(
    ("name", "options"),
    [
        ("modify_guild_member", {"communication_disabled_until": NEW_YEAR}),
        ("modify_guild_scheduled_event", {"scheduled_end_time": NEW_YEAR}),
        ("modify_guild_scheduled_event", {"recurrence_rule": RULE}),
    ],
)
async def test_the_real_client_says_the_same_about_a_time(
    name, options
) -> None:
    fake = testing.FakeContext().rest.make_client(restful.RESTClient)
    texts = []
    async with restful.RESTClient("test", url="http://127.0.0.1:1") as real:
        for client in (fake, real):
            with pytest.raises(ValueError, match="time zone") as caught:
                await getattr(client, name)(2, 7, **options)
            texts.append(str(caught.value))

    assert texts[0] == texts[1]
    assert f"`{next(iter(options))}`" in texts[0]
